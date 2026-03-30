# CM360 Conversion Path Insights

An automated, data-driven dashboard that analyzes Path To Conversion (P2C) reports from Campaign Manager 360 (CM360). This tool highlights channel assist ratios, overlaps, attribution, and multi-touch metrics to uncover the "hidden gems" in your marketing mix.

## Features
- **Direct Native API Integration**: Pulls reports directly from the CM360 API.
- **Conversion Attribution Breakdown**: Visualize multi-touch percentage, average path length, and assisted conversions vs last-click.
- **Overlap Matrix (Venn)**: See which channels synergize most frequently.
- **YouTube / Video Racking**: Keep track of the impact of the Google Video ecosystem before conversion.
- **Local CSV Upload**: Allows analyzing CSV reports downloaded directly from the CM360 UI.

## Prerequisites
- **Python 3.8+**
- (Optional) A Google Cloud Project with the **CM360 Reporting API** (`dfareporting`) enabled and OAuth 2.0 Client credentials downloaded as `client_secrets.json`. **This is only required if you want the app to automatically pull reports from the API.** If you prefer to manually upload CSV exports in the dashboard, no API configuration is needed!

## How to Set Up the CM360 API (Optional)

If you wish to use the automated API integration feature to pull your reports directly, you will need to provide your own OAuth 2.0 Client credentials:
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create or select a Google Cloud Project.
3. Navigate to **APIs & Services > Library** via the hamburger menu.
4. Search for the **Campaign Manager 360 API** and click **Enable**.
5. Navigate to **APIs & Services > OAuth consent screen**. 
   - Select **Internal** or **External** depending on your Google Workspace setup. 
   - Fill in the required fields (App name, support emails). You can skip the "Scopes" section completely.
   - **CRITICAL STEP (If External)**: In the 'Test users' step, make sure to add the Google account email you will be using to authenticate with Campaign Manager 360. If you don't add your email here, Google will block your login attempt later.
6. Navigate to **APIs & Services > Credentials**.
7. Click **+ CREATE CREDENTIALS** at the top and select **OAuth client ID**.
8. Under 'Application type', select **Desktop app**. Give it a descriptive name and click **Create**.
9. In the success popup (or back in your Credentials list), click the **Download JSON** button.
10. Move this downloaded file into the root folder of this project and rename it exactly to `client_secrets.json`.

## Quick Setup

1. **Clone the repository** (or download the files).
2. **Create a virtual environment (optional but recommended):**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. **Install the dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
4. **Configure your API Credentials:**
   Place your newly generated `client_secrets.json` file in the root directory (so it sits right next to `app.py`).
## Usage

### 1. Interactive Dashboard (Streamlit)
To visualize the reporting dashboard in your browser, run:
```bash
streamlit run app.py
```
This application allows you to:
- Enter your **Profile ID** and **Report ID(s)**.
- Pull data directly from CM360.
- Or, directly upload an existing offline CM360 Path To Conversion CSV.

*Note: In the first run, Google will prompt you to authenticate your CM360 user access in your browser.*

### 2. Command Line Analysis
You can generate text-based analysis on your terminal by running the insights script directly:
```bash
# Pulls the report configured via your saved config.ini (or prompt defaults)
python cm360_native_insights.py

# Alternatively, run analysis off a specific local offline CSV report:
python cm360_native_insights.py "path/to/report.csv"
```

## Privacy & Security
- The scripts run totally locally.
- Keep your `client_secrets.json` and generated `config.ini` files secure. These files are correctly included in the `.gitignore` to prevent leaking tokens or configuration to GitHub.
