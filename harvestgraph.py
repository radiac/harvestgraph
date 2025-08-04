#!/usr/bin/env python3
"""
Harvest Time Tracker - Download and visualize project time entries with issue tracking
"""
from __future__ import annotations

import os
import re
import json
from datetime import datetime, timedelta
from typing import Dict, List, Tuple
from dataclasses import dataclass, asdict

import requests
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np
import click
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

@dataclass
class TimeEntry:
    """
    Represents a time entry from Harvest
    """
    person: str
    description: str
    hours: float
    date: str
    task_name: str

class HarvestAPI:
    """
    Handles communication with the Harvest API
    """
    
    def __init__(self, access_token: str, account_id: str, cache_file: str = "cache.json"):
        self.access_token = access_token
        self.account_id = account_id
        self.base_url = "https://api.harvestapp.com/v2"
        self.cache_file = cache_file
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Harvest-Account-Id": account_id,
            "User-Agent": "HarvestTimeTracker"
        }
    
    def _load_cache(self) -> Dict:
        """
        Load cached data from JSON file
        """
        try:
            with open(self.cache_file, 'r') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
    
    def _save_cache(self, data: Dict):
        """
        Save data to cache file
        """
        with open(self.cache_file, 'w') as f:
            json.dump(data, f, indent=2)
    
    def _is_cache_valid(self, cache_data: Dict) -> bool:
        """
        Check if cache is from today
        """
        if not cache_data or 'retrieval_date' not in cache_data:
            return False
        
        cache_date = datetime.fromisoformat(cache_data['retrieval_date']).date()
        today = datetime.now().date()
        return cache_date >= today
    
    def _entries_from_cache(self, cache_data: Dict) -> List[TimeEntry]:
        """
        Convert cached entries back to TimeEntry objects
        """
        entries = []
        for entry_data in cache_data.get('time_entries', []):
            entries.append(TimeEntry(**entry_data))
        return entries
    
    def get_time_entries(self, project_ids: List[str] | str, days_back: int = 30, force_reload: bool = False) -> List[TimeEntry]:
        """
        Fetch time entries for one or more projects from the past N days
        Uses cache if data is from today, otherwise fetches fresh data
        """
        # Convert single project ID to list for uniform handling
        if isinstance(project_ids, str):
            project_ids = [project_ids]
        
        # Create cache key based on project IDs and date range
        cache_key = f"{'_'.join(sorted(project_ids))}_days_{days_back}"
        
        # Check cache (unless force reload is requested)
        if not force_reload:
            cache_data = self._load_cache()
            if cache_key in cache_data and self._is_cache_valid(cache_data[cache_key]):
                print("Using cached data...")
                return self._entries_from_cache(cache_data[cache_key])
        else:
            print("Force reloading data from Harvest API...")
        # Calculate date range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back)
        
        url = f"{self.base_url}/time_entries"
        base_params = {
            "from": start_date.strftime("%Y-%m-%d"),
            "to": end_date.strftime("%Y-%m-%d")
        }
        
        all_time_entries = []
        
        # Fetch entries for each project
        for project_id in project_ids:
            params = base_params.copy()
            params["project_id"] = project_id
            page = 1
            
            while True:
                params["page"] = page
                response = requests.get(url, headers=self.headers, params=params)
                response.raise_for_status()
                
                data = response.json()
                entries = data.get("time_entries", [])
                
                if not entries:
                    break
                
                for entry in entries:
                    user_name = entry.get("user", {}).get("name", "Unknown")
                    description = entry.get("notes", "No description")
                    hours = entry.get("hours", 0.0)
                    date = entry.get("spent_date", "")
                    task_name = entry.get("task", {}).get("name", "No task")
                    
                    all_time_entries.append(TimeEntry(
                        person=user_name,
                        description=description,
                        hours=hours,
                        date=date,
                        task_name=task_name
                    ))
                
                # Check if there are more pages
                if page >= data.get("total_pages", 1):
                    break
                page += 1
        
        # Cache the results
        cache_data = self._load_cache()
        cache_data[cache_key] = {
            'retrieval_date': datetime.now().isoformat(),
            'project_ids': project_ids,
            'days_back': days_back,
            'time_entries': [asdict(entry) for entry in all_time_entries]
        }
        self._save_cache(cache_data)
        
        return all_time_entries

class GitHubAPI:
    """
    Handles communication with the GitHub API to fetch issue information
    """
    
    def __init__(self, token: str, repo: str):
        self.token = token
        self.repo = repo
        self.base_url = "https://api.github.com"
        self.headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "HarvestTimeTracker"
        }
    
    def get_issue(self, issue_number: int) -> Dict:
        """
        Fetch a single issue by number
        """
        url = f"{self.base_url}/repos/{self.repo}/issues/{issue_number}"
        try:
            response = requests.get(url, headers=self.headers)
            if response.status_code == 200:
                return response.json()
            else:
                return {}
        except requests.exceptions.RequestException:
            return {}
    
    def get_issues_batch(self, issue_numbers: List[int]) -> Dict[int, str]:
        """
        Fetch multiple issues and return a mapping of issue_number -> title
        """
        issue_titles = {}
        
        for issue_num in issue_numbers:
            issue_data = self.get_issue(issue_num)
            if issue_data and 'title' in issue_data:
                issue_titles[issue_num] = issue_data['title']
            else:
                issue_titles[issue_num] = "Unknown Issue"
        
        return issue_titles

class IssueTracker:
    """
    Handles extraction and processing of issue numbers from time entries
    """
    
    @staticmethod
    def extract_issue_numbers(text: str) -> List[str]:
        """
        Extract issue numbers in the format #12345 from text
        """
        pattern = r'#(\d+)'
        matches = re.findall(pattern, text)
        return [f"#{match}" for match in matches]
    
    @staticmethod
    def extract_all_issue_numbers(entry: TimeEntry) -> List[str]:
        """
        Extract issue numbers prioritizing description first, then task name if none found
        """
        # First try description
        issues = IssueTracker.extract_issue_numbers(entry.description)
        
        # If no issues found in description, try task name
        if not issues:
            issues = IssueTracker.extract_issue_numbers(entry.task_name)
        
        return issues
    
    @staticmethod
    def process_entries_by_issues(time_entries: List[TimeEntry], include_uncategorized: bool = False) -> Dict[str, List[Tuple[str, str, float]]]:
        """
        Group entries by issue numbers, splitting time equally if multiple issues
        Returns: {issue_number: [(person, description, time), ...]}
        """
        issue_data = {}
        
        for entry in time_entries:
            issues = IssueTracker.extract_all_issue_numbers(entry)
            
            if not issues:
                # No issue number found
                if include_uncategorized:
                    issues = ["No Issue"]
                else:
                    # Skip entries without issue numbers when not including uncategorized
                    continue
            
            # Split time equally among all issues
            time_per_issue = entry.hours / len(issues)
            
            for issue in issues:
                if issue not in issue_data:
                    issue_data[issue] = []
                
                issue_data[issue].append((
                    entry.person,
                    entry.description,
                    time_per_issue
                ))
        
        return issue_data

class Visualizer:
    """
    Creates visualizations of the time tracking data
    """
    
    # Professional color palette
    COLORS = [
        '#2E86AB', '#A23B72', '#F18F01', '#C73E1D', '#8E44AD',
        '#16A085', '#F39C12', '#E74C3C', '#3498DB', '#9B59B6',
        '#1ABC9C', '#F1C40F', '#E67E22', '#34495E', '#95A5A6'
    ]
    
    @staticmethod
    def _setup_professional_style():
        """
        Set up professional matplotlib styling
        """
        plt.style.use('default')
        plt.rcParams['figure.facecolor'] = 'white'
        plt.rcParams['axes.facecolor'] = '#f8f9fa'
        plt.rcParams['axes.edgecolor'] = '#dee2e6'
        plt.rcParams['axes.linewidth'] = 0.8
        plt.rcParams['axes.axisbelow'] = True
        plt.rcParams['grid.color'] = '#e9ecef'
        plt.rcParams['grid.alpha'] = 0.6
        plt.rcParams['font.family'] = 'sans-serif'
        plt.rcParams['font.sans-serif'] = ['Arial', 'DejaVu Sans', 'Liberation Sans']
        plt.rcParams['font.size'] = 10
        plt.rcParams['axes.titlesize'] = 14
        plt.rcParams['axes.labelsize'] = 11
        plt.rcParams['xtick.labelsize'] = 9
        plt.rcParams['ytick.labelsize'] = 9
    
    @staticmethod
    def create_issue_time_chart(issue_data: Dict[str, List[Tuple[str, str, float]]], chart_type: str = "bar"):
        """
        Create a professional chart showing time spent per issue
        """
        Visualizer._setup_professional_style()
        
        # Calculate total time per issue
        issue_totals = {}
        for issue, entries in issue_data.items():
            total_time = sum(entry[2] for entry in entries)
            issue_totals[issue] = total_time
        
        # Sort by time spent
        sorted_issues = sorted(issue_totals.items(), key=lambda x: x[1], reverse=True)
        
        # Format issue labels with GitHub issue names
        issues = []
        times = [item[1] for item in sorted_issues]
        
        # Extract issue numbers for GitHub API lookup
        issue_numbers = []
        for item in sorted_issues:
            if item[0].startswith('#'):
                try:
                    issue_num = int(item[0][1:])  # Remove # and convert to int
                    issue_numbers.append(issue_num)
                except ValueError:
                    pass
        
        # Fetch issue titles from GitHub if we have GitHub config
        github_token = os.getenv("GITHUB_TOKEN")
        github_repo = os.getenv("GITHUB_REPO")
        issue_titles = {}
        
        if github_token and github_repo and issue_numbers:
            try:
                github = GitHubAPI(github_token, github_repo)
                issue_titles = github.get_issues_batch(issue_numbers)
            except Exception as e:
                print(f"Warning: Could not fetch GitHub issues: {e}")
        
        # Create formatted labels
        for item in sorted_issues:
            if item[0].startswith('#'):
                try:
                    issue_num = int(item[0][1:])
                    if issue_num in issue_titles:
                        issues.append(f"{item[0]} - {issue_titles[issue_num]}")
                    else:
                        issues.append(item[0])  # Just show #123 if no GitHub data
                except ValueError:
                    issues.append(item[0])
            else:
                issues.append(item[0])
        
        if chart_type == "pie":
            fig, ax = plt.subplots(figsize=(12, 8))
            
            # Create pie chart with professional styling
            wedges, texts, autotexts = ax.pie(
                times, 
                labels=issues, 
                autopct='%1.1f%%',
                startangle=90,
                colors=Visualizer.COLORS[:len(issues)],
                explode=[0.05 if i == 0 else 0 for i in range(len(issues))],  # Explode largest slice
                shadow=True,
                textprops={'fontsize': 10}
            )
            
            # Style the text
            for autotext in autotexts:
                autotext.set_color('white')
                autotext.set_fontweight('bold')
                autotext.set_fontsize(9)
            
            ax.set_title("Time Distribution by Issue", fontsize=16, fontweight='bold', pad=20)
            
        else:  # bar chart - horizontal layout
            fig, ax = plt.subplots(figsize=(12, 8))
            
            # Create gradient colors
            colors = plt.cm.viridis(np.linspace(0.2, 0.9, len(issues)))
            
            # Create horizontal bars extending left from right edge
            bars = ax.barh(range(len(issues)), [-t for t in times], color=colors, 
                          edgecolor='white', linewidth=0.8, alpha=0.9)
            
            # Add value labels on bars (left side of bars)
            for i, (bar, time) in enumerate(zip(bars, times)):
                width = abs(bar.get_width())
                ax.text(-width - max(times)*0.01, bar.get_y() + bar.get_height()/2.,
                       f'{time:.1f}h', ha='right', va='center', fontweight='bold')
            
            # Styling (no axis labels)
            ax.set_title("Time Spent by Issue", fontsize=16, fontweight='bold', pad=20)
            ax.set_yticks(range(len(issues)))
            ax.set_yticklabels(issues)
            ax.yaxis.tick_right()  # Move y-axis labels to right side
            ax.grid(True, alpha=0.3, axis='x')
            ax.spines['top'].set_visible(False)
            ax.spines['left'].set_visible(False)
            ax.set_xlim(-max(times) * 1.15, 0)
            
            # Invert y-axis to show highest values at top
            ax.invert_yaxis()
        
        plt.tight_layout()
        plt.show()
    
    @staticmethod
    def create_person_time_chart(issue_data: Dict[str, List[Tuple[str, str, float]]]):
        """
        Create a professional chart showing time spent per person
        """
        Visualizer._setup_professional_style()
        
        person_totals = {}
        
        for entries in issue_data.values():
            for person, _, time in entries:
                person_totals[person] = person_totals.get(person, 0) + time
        
        # Sort by time spent
        sorted_people = sorted(person_totals.items(), key=lambda x: x[1], reverse=True)
        
        people = [item[0] for item in sorted_people]
        times = [item[1] for item in sorted_people]
        
        fig, ax = plt.subplots(figsize=(12, 7))
        
        # Create horizontal bars extending left from right edge
        colors = Visualizer.COLORS[:len(people)]
        bars = ax.barh(range(len(people)), [-t for t in times], color=colors, 
                      edgecolor='white', linewidth=0.8, alpha=0.9)
        
        # Add value labels on bars (left side of bars)
        for i, (bar, time) in enumerate(zip(bars, times)):
            width = abs(bar.get_width())
            ax.text(-width - max(times)*0.01, bar.get_y() + bar.get_height()/2.,
                   f'{time:.1f}h', ha='right', va='center', fontweight='bold')
        
        # Styling (no axis labels)
        ax.set_title("Time Spent by Person", fontsize=16, fontweight='bold', pad=20)
        ax.set_yticks(range(len(people)))
        ax.set_yticklabels(people)
        ax.yaxis.tick_right()  # Move y-axis labels to right side
        ax.grid(True, alpha=0.3, axis='x')
        ax.spines['top'].set_visible(False)
        ax.spines['left'].set_visible(False)
        ax.set_xlim(-max(times) * 1.15, 0)
        
        # Invert y-axis to show highest values at top
        ax.invert_yaxis()
        
        plt.tight_layout()
        plt.show()

@click.command()
@click.option('--reload', is_flag=True, help='Force reload data from Harvest API (ignore cache)')
@click.option('--full', is_flag=True, help='Include uncategorized time entries (without issue numbers)')
@click.option('--users', is_flag=True, help='Show additional chart with time breakdown by person')
def main(reload: bool, full: bool, users: bool):
    """
    Harvest Time Tracker - Download and visualize project time entries with issue tracking
    """
    # Get configuration from environment
    access_token = os.getenv("HARVEST_ACCESS_TOKEN")
    account_id = os.getenv("HARVEST_ACCOUNT_ID")
    project_ids_str = os.getenv("HARVEST_PROJECTS", "")
    github_token = os.getenv("GITHUB_TOKEN")
    github_repo = os.getenv("GITHUB_REPO")
    
    if not all([access_token, account_id, project_ids_str]):
        click.echo("Error: Please set HARVEST_ACCESS_TOKEN, HARVEST_ACCOUNT_ID, and HARVEST_PROJECTS in .env file", err=True)
        return
    
    # GitHub integration is optional
    if github_token and github_repo:
        click.echo(f"📱 GitHub integration enabled for {github_repo}")
    else:
        click.echo("⚠️  GitHub integration disabled (GITHUB_TOKEN/GITHUB_REPO not set)")
    
    # Parse project IDs (comma-separated)
    project_ids = [pid.strip() for pid in project_ids_str.split(",") if pid.strip()]
    
    # Display options being used
    if reload:
        click.echo("🔄 Force reload enabled - ignoring cache")
    if full:
        click.echo("📊 Full mode enabled - including uncategorized time entries")
    if users:
        click.echo("👥 User breakdown chart enabled")
    
    try:
        # Initialize Harvest API client
        harvest = HarvestAPI(access_token, account_id)
        
        # Fetch time entries
        click.echo(f"Fetching time entries from Harvest for {len(project_ids)} project(s)...")
        time_entries = harvest.get_time_entries(project_ids, force_reload=reload)
        
        if not time_entries:
            click.echo("No time entries found for the specified project(s) in the past 30 days.")
            return
        
        click.echo(f"Found {len(time_entries)} time entries")
        
        # Process by issues
        issue_data = IssueTracker.process_entries_by_issues(time_entries, include_uncategorized=full)
        
        if not issue_data:
            if not full:
                click.echo("\n⚠️  No entries with issue numbers found. Use --full to include uncategorized time.")
            else:
                click.echo("\n⚠️  No time entries found.")
            return
        
        # Calculate statistics
        total_categorized_time = sum(sum(entry[2] for entry in entries) for entries in issue_data.values())
        total_all_time = sum(entry.hours for entry in time_entries)
        uncategorized_time = total_all_time - total_categorized_time
        
        # Print statistics
        click.echo(f"\n📈 Summary:")
        click.echo(f"Total time entries: {len(time_entries)}")
        click.echo(f"Total time logged: {total_all_time:.2f} hours")
        if not full and uncategorized_time > 0:
            click.echo(f"Categorized time: {total_categorized_time:.2f} hours")
            click.echo(f"Uncategorized time: {uncategorized_time:.2f} hours (use --full to include)")
        
        # Print raw data
        click.echo("\nRaw time entries:")
        click.echo("-" * 100)
        for entry in time_entries:
            issues = IssueTracker.extract_all_issue_numbers(entry)
            issue_indicator = "✅" if issues else "❌"
            click.echo(f"{issue_indicator} {entry.person:<20} | {entry.hours:>6.2f}h | {entry.task_name:<25} | {entry.description}")
        
        # Process by issues
        issue_data = IssueTracker.process_entries_by_issues(time_entries, include_uncategorized=full)
        
        # Print issue summary
        click.echo("\nTime by issue:")
        click.echo("-" * 80)
        for issue, entries in issue_data.items():
            total_time = sum(entry[2] for entry in entries)
            click.echo(f"{issue}: {total_time:.2f} hours")
            for person, desc, time in entries:
                click.echo(f"  {person:<20} | {time:>6.2f}h | {desc[:50]}...")
            click.echo()
        
        # Create visualizations
        click.echo("Creating visualizations...")
        click.echo("\n📊 Generating professional charts...")
        Visualizer.create_issue_time_chart(issue_data, "bar")
        
        if users:
            Visualizer.create_person_time_chart(issue_data)
        
        charts_created = "Charts" if users else "Chart"
        click.echo(f"✅ {charts_created} created successfully!")
        
    except requests.exceptions.RequestException as e:
        click.echo(f"Error connecting to Harvest API: {e}", err=True)
    except Exception as e:
        click.echo(f"An error occurred: {e}", err=True)

if __name__ == "__main__":
    main()