# Harvest Time Tracker

A Python script to connect to Harvest, download project time entries, extract issue numbers, and create visualizations.

## Features

- Fetches time entries from Harvest API for the past 30 days
- Extracts issue numbers in format `#12345` from descriptions
- Splits time equally when multiple issues are referenced
- Creates bar and pie charts showing time distribution
- Shows time by person and by issue

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Create a `.env` file based on `.env.example`:
   ```bash
   cp .env.example .env
   ```

3. Fill in your credentials:

   **Harvest (Required):**
   - `HARVEST_ACCESS_TOKEN`: Your Harvest personal access token (see below)
   - `HARVEST_ACCOUNT_ID`: Your Harvest account ID (see below)
   - `HARVEST_PROJECTS`: Comma-separated list of project IDs (e.g., `123,456`)

   **GitHub (Optional - for issue names):**
   - `GITHUB_TOKEN`: Your GitHub personal access token (see below)
   - `GITHUB_REPO`: Repository in format `owner/repository-name` (e.g., `microsoft/vscode`)

## Getting API Tokens

### Harvest Access Token & Account ID

1. **Login to Harvest**: Go to [getharvest.com](https://getharvest.com) and login to your account

2. **Navigate to Developers**: 
   - Click your profile picture (top right)
   - Select "Account Settings" or go to `https://id.getharvest.com/developers`

3. **Create Personal Access Token**:
   - Click "Create New Personal Access Token"
   - Give it a descriptive name (e.g., "Time Tracker Script")
   - Click "Create Token"
   - **Copy the token immediately** - you won't see it again!

4. **Find your Account ID**:
   - In the same Developers page, look for "Account ID" 
   - It's usually a number like `12345`
   - Or check the URL when you're in Harvest: `https://YOURCOMPANY.harvestapp.com` - the account ID is in API responses

5. **Find Project IDs**:
   - Go to your Harvest dashboard
   - Navigate to Projects
   - Click on a project and check the URL: `https://YOURCOMPANY.harvestapp.com/projects/PROJECTID`
   - The number at the end is your project ID

### GitHub Personal Access Token (Optional)

1. **Login to GitHub**: Go to [github.com](https://github.com) and login

2. **Navigate to Settings**:
   - Click your profile picture (top right)
   - Select "Settings"

3. **Go to Personal Access Tokens**:
   - In the left sidebar, scroll down to find "Developer settings"
   - Click "Developer settings"
   - Click "Personal access tokens"
   - Select "Fine-grained tokens" or "Tokens (classic)" - recommend "Tokens (classic)"

4. **Generate New Token**:
   - Click "Generate new token (classic)"
   - You may need to confirm your password
   - Give it a descriptive name (e.g., "Harvest Time Tracker")
   - Set expiration (recommend 30 days, 90 days, or 1 year)
   - **Select scopes**: 
     - For **public repositories**: Check "public_repo" (Access public repositories) - **Recommended**
     - For **private repositories**: Check "repo" (Full control of private repositories) - **⚠️ This gives read/write access to ALL your private repos!**
     - **Note**: We only need read access to issues, but GitHub's classic tokens don't have granular permissions
     - **Recommendation**: If possible, use public repositories or ask your org admin to set up the integration
   - Scroll down and click "Generate token"

5. **Copy the Token**:
   - **Copy the token immediately** - GitHub will only show it once!
   - Store it securely in your password manager or secure notes

6. **Repository Format**:
   - Format: `owner/repository-name` or `organization/repository-name`
   - Example: `microsoft/vscode`, `facebook/react`, `your-username/your-repo`, `your-org/project-name`
   - You can find this in the GitHub URL: `https://github.com/owner/repository-name`

**Note for Organization Repositories:**
- If the repository belongs to an organization you don't admin, you have a few options:
  1. **Public repos**: Use "public_repo" scope - this should work without organization approval
  2. **Private repos**: You'll need organization admin to approve your token or grant you access
  3. **Alternative**: Ask your organization admin to create a token and share the `GITHUB_TOKEN` with you
  4. **Fallback**: Skip GitHub integration entirely - the script will work fine, just showing issue numbers like `#123` instead of `#123 - Issue Title`

**Security Consideration:**
The "repo" scope is quite powerful - it allows reading/writing code, issues, pull requests, and more across ALL your private repositories. Our script only reads issue titles, but the token could theoretically be used for much more. Consider:
- Using short expiration periods (30 days max)
- Only using this for trusted, internal tools
- Preferring the "Skip GitHub integration" option if you're concerned about security

## Usage

```bash
python harvestgraph.py [OPTIONS]
```

### Options

- `--reload`: Force reload data from Harvest API (ignore cache)
- `--full`: Include uncategorized time entries (without issue numbers)
- `--users`: Show additional chart with time breakdown by person

### Examples

```bash
# Basic usage (shows only entries with issue numbers, uses cache if available)
python harvestgraph.py

# Include uncategorized entries
python harvestgraph.py --full

# Force reload from API
python harvestgraph.py --reload

# Force reload and include uncategorized
python harvestgraph.py --reload --full

# Show user breakdown chart
python harvestgraph.py --users

# All options combined
python harvestgraph.py --reload --full --users
```

The script will:
1. Connect to Harvest API
2. Download time entries for the specified project(s) (or use cache)
3. Combine data from all projects into one dataset
4. Parse and group by issue numbers (from descriptions or task names)
5. Display summary statistics and raw entries with visual indicators
6. Show interactive professional charts combining data from all projects

## Output

- **Summary statistics**: Total entries, time logged, categorized vs uncategorized breakdown
- **Raw entries**: All time entries with visual indicators (✅ has issues, ❌ no issues)
- **Issue breakdown**: Time grouped by issue numbers with person details
- **Interactive charts**: Professional matplotlib visualizations
- **Caching**: Data cached daily in `cache.json` for faster subsequent runs
- **Smart issue detection**: Checks both description and task name, prioritizing description
- **GitHub integration**: Fetches real issue titles for better chart labels (format: `#123 - Fix bug in login`)