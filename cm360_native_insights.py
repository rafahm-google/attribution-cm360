import os
import io
import time
import pandas as pd
from itertools import combinations
from collections import Counter
import sys
import configparser

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from dotenv import load_dotenv

load_dotenv()

# CM360 API Scopes
SCOPES = ['https://www.googleapis.com/auth/dfareporting']

def get_config():
    config = configparser.ConfigParser()
    if os.path.exists('config.ini'):
        config.read('config.ini')
        if 'CM360' in config:
            profile_id = config['CM360'].get('PROFILE_ID', '10123029')
            report_ids_raw = config['CM360'].get('REPORT_IDS', '1634278269')
            report_ids = [r.strip() for r in report_ids_raw.split(',') if r.strip()]
            return profile_id, report_ids
    return '10123029', ['1634278269']

# --- 1. CM360 Authentication ---
def authenticate_cm360():
    print("Authenticating with CM360...")
    creds = None
    if not os.path.exists('client_secrets.json'):
        raise FileNotFoundError("Please ensure 'client_secrets.json' is in the same directory as this script.")
    
    flow = InstalledAppFlow.from_client_secrets_file('client_secrets.json', SCOPES)
    creds = flow.run_local_server(port=0)
    
    return build('dfareporting', 'v5', credentials=creds)

# --- 2. Trigger & Download Report ---
def download_file_by_id(service, report_id, file_id):
    request = service.files().get_media(reportId=report_id, fileId=file_id)
    downloaded_data = io.BytesIO()
    downloader = MediaIoBaseDownload(downloaded_data, request)
    
    done = False
    while done is False:
        status, done = downloader.next_chunk()
        print(f"Download {int(status.progress() * 100)}%.")
        
    downloaded_data.seek(0)
    filename = f"report_{report_id}_{file_id}.csv"
    with open(filename, "wb") as f:
        f.write(downloaded_data.read())
    return filename

def run_and_download_report(service, profile_id, report_id):
    from datetime import datetime
    
    print(f"Checking for existing completed reports from today for {report_id}...")
    try:
        files_request = service.reports().files().list(profileId=profile_id, reportId=report_id, sortField='LAST_MODIFIED_TIME', sortOrder='DESCENDING', maxResults=1)
        files_response = files_request.execute()
        items = files_response.get('items', [])
        
        if items:
            latest_file = items[0]
            if latest_file['status'] == 'REPORT_AVAILABLE':
                last_modified_ms = int(latest_file['lastModifiedTime'])
                last_modified_date = datetime.fromtimestamp(last_modified_ms / 1000.0).date()
                today_date = datetime.today().date()
                
                if last_modified_date == today_date:
                    print(f"Found report from today (File ID: {latest_file['id']}). Skipping generation and downloading...")
                    return download_file_by_id(service, report_id, latest_file['id'])
    except Exception as e:
        print(f"Could not check for existing files: {e}")

    print(f"Triggering report {report_id}...")
    report_file = service.reports().run(profileId=profile_id, reportId=report_id).execute()
    file_id = report_file['id']
    
    print(f"Report triggered. File ID: {file_id}. Waiting for completion...")
    
    while True:
        file_status = service.files().get(reportId=report_id, fileId=file_id).execute()
        status = file_status['status']
        if status == 'REPORT_AVAILABLE':
            print("Report is available! Downloading...")
            break
        elif status == 'FAILED':
            raise Exception("Report generation failed in CM360.")
        
        time.sleep(180)
    
    return download_file_by_id(service, report_id, file_id)


# --- 3. Parse and Analyze local CSV ---
def parse_and_analyze_cm360(csv_path):
    print(f"\n--- Analyzing File: {csv_path} ---")
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        
    header_idx = 0
    for i, line in enumerate(lines):
        if 'Conversion ID' in line and 'Total Conversions' in line:
            header_idx = i
            break
            
    df_raw = pd.read_csv(csv_path, skiprows=header_idx, low_memory=False)
    df_raw = df_raw.dropna(subset=['Conversion ID'])
    df_raw = df_raw[~df_raw['Conversion ID'].astype(str).str.contains('Grand Total')]
    
    possible_site_cols = ['Site (CM360)', 'Site', 'Placement', 'Placement (CM360)', 'Channel', 'Channel Grouping', 'Campaign (CM360)', 'Campaign', 'Advertiser']
    site_col = next((c for c in possible_site_cols if c in df_raw.columns), None)
    if not site_col:
        raise KeyError(f"Could not automatically determine the site/channel column.")

    df_raw['Interaction Date/Time'] = df_raw['Interaction Date/Time'].fillna('')
    
    paths_df = df_raw[df_raw['Interaction Date/Time'] != ''].copy()
    paths_df['Interaction Number'] = pd.to_numeric(paths_df['Interaction Number'], errors='coerce')
    paths_df = paths_df.sort_values(['Conversion ID', 'Interaction Number'])
    
    conversion_paths = paths_df.groupby('Conversion ID')[site_col].apply(lambda x: list(x.astype(str))).reset_index()
    conversion_paths.columns = ['Conversion ID', 'channel_list']
    
    conversion_paths['Path'] = conversion_paths['channel_list'].apply(lambda x: ' > '.join(x))
    
    conv_totals = df_raw[df_raw['Interaction Date/Time'] == ''].copy()
    conv_totals['Total Conversions'] = pd.to_numeric(conv_totals['Total Conversions'], errors='coerce').fillna(0)
    
    df = pd.merge(conversion_paths, conv_totals[['Conversion ID', 'Total Conversions']], on='Conversion ID', how='left')
    conv_col = 'Total Conversions'
    df[conv_col] = pd.to_numeric(df[conv_col], errors='coerce').fillna(0)
    
    total_conversions_all = df[conv_col].sum()
    if total_conversions_all == 0:
        return None
        
    # --- METRICS CALCULATION ---
    df['last_click'] = df['channel_list'].apply(lambda x: x[-1] if x else 'Unknown')
    last_click_conv = df.groupby('last_click')[conv_col].sum()
    
    df['first_click'] = df['channel_list'].apply(lambda x: x[0] if x else 'Unknown')
    first_click_conv = df.groupby('first_click')[conv_col].sum()

    df['unique_channels'] = df['channel_list'].apply(lambda x: list(set(x)))
    unique_participation = df.explode('unique_channels').groupby('unique_channels')[conv_col].sum()
    
    attribution_compare = pd.DataFrame({
        'Total_Path_Participation': unique_participation,
        'First_Click_Conversions': first_click_conv,
        'Last_Click_Conversions': last_click_conv
    }).fillna(0)
    
    attribution_compare['Assisted_Conversions'] = attribution_compare['Total_Path_Participation'] - attribution_compare['Last_Click_Conversions']
    attribution_compare['Assist_Ratio'] = attribution_compare['Assisted_Conversions'] / (attribution_compare['Last_Click_Conversions'].replace(0, 1))
    attribution_compare = attribution_compare.sort_values(by='Total_Path_Participation', ascending=False)
    
    df['unique_channel_count'] = df['unique_channels'].apply(len)
    multi_channel_df = df[df['unique_channel_count'] > 1]
    best_combinations = multi_channel_df.groupby('Path')[conv_col].sum().sort_values(ascending=False).head(10).reset_index()
    
    pair_counts = Counter()
    for idx, row in df.iterrows():
        chans = sorted(row['unique_channels'])
        convs = row[conv_col]
        for pair in combinations(chans, 2):
            pair_counts[f"{pair[0]} & {pair[1]}"] += convs
            
    top_overlaps = pd.Series(pair_counts).sort_values(ascending=False).head(10).reset_index()
    if not top_overlaps.empty:
        top_overlaps.columns = ['Overlap Pairs', 'Conversions']
    else:
        top_overlaps = pd.DataFrame(columns=['Overlap Pairs', 'Conversions'])
        
    # Build a multidimensional Venn Diagram (Overlap Matrix) for the top 12 channels
    top_12_chans = unique_participation.sort_values(ascending=False).head(12).index.tolist()
    overlap_matrix = pd.DataFrame(0.0, index=top_12_chans, columns=top_12_chans)
    for idx, row in df.iterrows():
        chans = row['unique_channels']
        convs = row[conv_col]
        valid_chans = [c for c in chans if c in top_12_chans]
        for c1 in valid_chans:
            for c2 in valid_chans:
                overlap_matrix.at[c1, c2] += convs
                
    def has_youtube(channels):
        for c in channels:
            c_low = c.lower()
            if 'youtube' in c_low or ' yt ' in c_low or 'video' in c_low:
                return True
        return False
        
    df['has_youtube'] = df['unique_channels'].apply(has_youtube)
    youtube_convs = df[df['has_youtube']][conv_col].sum()
    youtube_pct = (youtube_convs / total_conversions_all) * 100

    df['path_length'] = df['channel_list'].apply(len)
    multi_touch_convs = df[df['path_length'] > 1][conv_col].sum()
    multi_touch_pct = (multi_touch_convs / total_conversions_all) * 100
    weighted_avg_path_length = (df['path_length'] * df[conv_col]).sum() / total_conversions_all

    def is_search_ad(c):
        c_low = c.lower()
        return 'search' in c_low or 'google' in c_low or 'bing' in c_low
        
    df['is_decided'] = df.apply(lambda row: row['path_length'] == 1 and is_search_ad(row['last_click']), axis=1)
    
    decided_convs = df[df['is_decided']][conv_col].sum()
    undecided_convs = total_conversions_all - decided_convs
    decided_pct = (decided_convs / total_conversions_all) * 100
    undecided_pct = (undecided_convs / total_conversions_all) * 100
    
    return {
        'total_conversions_all': total_conversions_all,
        'attribution_compare': attribution_compare,
        'best_combinations': best_combinations,
        'top_overlaps': top_overlaps,
        'overlap_matrix': overlap_matrix,
        'youtube_pct': youtube_pct,
        'youtube_convs': youtube_convs,
        'multi_touch_pct': multi_touch_pct,
        'weighted_avg_path_length': weighted_avg_path_length,
        'decided_pct': decided_pct,
        'decided_convs': decided_convs,
        'undecided_pct': undecided_pct,
        'undecided_convs': undecided_convs
    }

def print_metrics(metrics):
    if not metrics:
        print("No valid metrics found.")
        return
        
    m = metrics
    print("\n" + "="*80)
    print(" 📊 NATIVE CM360 ATTRIBUTION INSIGHTS REPORT")
    print("="*80)
    print(f"Total Conversions Analyzed: {m['total_conversions_all']:,.2f}")
    
    print("\n--- 1. Highest Last Click Conversions ---")
    top_last_click = m['attribution_compare'].sort_values(by='Last_Click_Conversions', ascending=False)
    for index, row in top_last_click.head(5).iterrows():
        print(f"• {index}: {row['Last_Click_Conversions']:,.2f} conversions")
        
    print("\n--- 2. Highest Assists ---")
    top_assists = m['attribution_compare'].sort_values(by='Assisted_Conversions', ascending=False)
    for index, row in top_assists.head(5).iterrows():
        print(f"• {index}: {row['Assisted_Conversions']:,.2f} assists")

    print("\n--- 3. Top Performing Combinations (Paths >1 Channel) ---")
    if not m['best_combinations'].empty:
        # Since it's reset_index(), columns are Path and Total Conversions
        for idx, row in m['best_combinations'].iterrows():
            print(f"{idx+1}. {row['Path']} ({row['Total Conversions']:,.2f} convs)")

    print("\n--- 4. Top Channel Overlap Pairs ---")
    if not m['top_overlaps'].empty:
        for idx, row in m['top_overlaps'].iterrows():
            print(f"{idx+1}. {row['Overlap Pairs']} ({row['Conversions']:,.2f} convs overall participation)")

    print("\n--- 5. Under-Valued Channels by Last Click Attribution ---")
    meaningful = m['attribution_compare'][m['attribution_compare']['Total_Path_Participation'] > (m['total_conversions_all'] * 0.01)]
    top_undervalued = meaningful.sort_values(by='Assist_Ratio', ascending=False)
    for index, row in top_undervalued.head(5).iterrows():
        print(f"• {index}: Assist Ratio {row['Assist_Ratio']:.2f}")

    print("\n--- 6. Top Channels that Initiate the Conversion ---")
    top_first = m['attribution_compare'].sort_values(by='First_Click_Conversions', ascending=False)
    for index, row in top_first.head(5).iterrows():
        print(f"• {index}: {row['First_Click_Conversions']:,.2f} First clicks")

    print(f"\n--- 7. YouTube Impact ---\n• {m['youtube_pct']:.1f}%")
    print(f"\n--- 8. MTA Validation ---\n• {m['multi_touch_pct']:.1f}% Multi-touch")
    print(f"\n--- 9. Decided vs Undecided User Split ---\n• Decided: {m['decided_pct']:.1f}% | Undecided: {m['undecided_pct']:.1f}%")
    print("="*80)

# --- MAIN EXECUTION ---
if __name__ == "__main__":
    if len(sys.argv) > 1:
        metrics = parse_and_analyze_cm360(sys.argv[1])
        print_metrics(metrics)
    else:
        profile_id, report_ids = get_config()
        print(f"Starting Auto-Download Workflow (Profile: {profile_id}, Reports: {report_ids})")
        try:
            service = authenticate_cm360()
            for report_id in report_ids:
                filename = run_and_download_report(service, profile_id, report_id)
                metrics = parse_and_analyze_cm360(filename)
                print_metrics(metrics)
        except Exception as e:
            print(f"API Error: {e}")
