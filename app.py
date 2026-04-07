import streamlit as st
import pandas as pd
import boto3
import time
import io
import pytz
from datetime import datetime
import os

# Premium Dark Theme & Layout Configuration
st.set_page_config(page_title="NBA Intelligence | Game Day Insights", page_icon="🏀", layout="wide")

st.markdown("""
<style>
    /* Main Background */
    .stApp {
        background: linear-gradient(135deg, #0d1117 0%, #161b22 100%);
        color: #f0f6fc;
    }
    
    /* Metric Styling */
    div[data-testid="stMetric"] {
        background-color: #21262d;
        border: 1px solid #30363d;
        padding: 15px;
        border-radius: 12px;
        color: #58a6ff;
    }
    div[data-testid="stMetricLabel"] { color: #8b949e !important; }
    div[data-testid="stMetricValue"] { color: #ffffff !important; }

    /* Matchup Card */
    .matchup-container {
        background-color: #1c2128;
        border: 1px solid #444c56;
        border-radius: 16px;
        padding: 24px;
        margin-bottom: 24px;
        transition: transform 0.2s;
    }
    .matchup-container:hover {
        border-color: #58a6ff;
        transform: translateY(-2px);
    }

    /* Typography */
    .team-header {
        font-size: 1.8rem;
        font-weight: 800;
        letter-spacing: -0.5px;
        color: #ffffff;
        margin-bottom: 4px;
    }
    .insight-box {
        background-color: rgba(88, 166, 255, 0.1);
        border-left: 4px solid #58a6ff;
        padding: 12px;
        border-radius: 4px;
        margin-top: 12px;
    }
    .badge {
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: bold;
        text-transform: uppercase;
    }
    .badge-red { background-color: #da3633; color: white; }
    .badge-blue { background-color: #1f6feb; color: white; }
</style>
""", unsafe_allow_html=True)

st.title("🏀 NBA Intelligence Dashboard")
st.markdown("### Real-time Matchup Insights & Betting Analytics")

@st.cache_data(ttl=600) # Faster refresh for live feel
def get_daily_slate():
    """Queries the AWS Athena `marts_daily_slate` table."""
    client = boto3.client('athena', region_name='us-west-2')
    s3_client = boto3.client('s3', region_name='us-west-2')
    
    est = pytz.timezone('US/Eastern')
    today_str = datetime.now(est).strftime('%Y-%m-%d')
    
    query = f"SELECT * FROM nba_dashboard_db.marts_daily_slate WHERE game_date = DATE '{today_str}'"
    response = client.start_query_execution(
        QueryString=query,
        QueryExecutionContext={'Database': 'nba_dashboard_db'},
        ResultConfiguration={'OutputLocation': 's3://nba-dashboard-athena-results-jhk/streamlit/'}
    )
    
    query_id = response['QueryExecutionId']
    
    display_date = datetime.strptime(today_str, '%Y-%m-%d').strftime('%B %-d').replace(' %-d', f" {int(datetime.strptime(today_str, '%Y-%m-%d').strftime('%d'))}")
    if os.name != 'nt': # Unix-like
        display_date = datetime.strptime(today_str, '%Y-%m-%d').strftime('%B %-d')
        
    with st.spinner(f"Synchronizing with {display_date} Intelligence..."):
        while True:
            status = client.get_query_execution(QueryExecutionId=query_id)
            state = status['QueryExecution']['Status']['State']
            if state in ['SUCCEEDED', 'FAILED', 'CANCELLED']:
                break
            time.sleep(1)
            
    if state == 'SUCCEEDED':
        s3_key = f"streamlit/{query_id}.csv"
        obj = s3_client.get_object(Bucket="nba-dashboard-athena-results-jhk", Key=s3_key)
        df = pd.read_csv(io.BytesIO(obj['Body'].read()))
        
        # Return the retrieved data; if empty, main() will handle Demo display.
        return df
    else:
        st.error(f"Data Retrieval Failed: {status['QueryExecution']['Status']['StateChangeReason']}")
        return pd.DataFrame()

def main():
    df = get_daily_slate()
    
    if df.empty:
        st.warning("Live data warehouse unreachable or empty. Loading Demonstration Set for Portfolio Review.")
        # High-Fidelity Portfolio Demonstration Data
        est = pytz.timezone('US/Eastern')
        today_str = datetime.now(est).strftime('%Y-%m-%d')
        demo_data = [
            {'away_team': 'Lakers', 'away_team_id': 1610612747, 'home_team': 'Warriors', 'home_team_id': 1610612744, 'commence_time': '7:30 PM EST', 'spread_away': '+3.5', 'total_over': '228.5', 'away_players_out': 2, 'home_players_out': 0, 'ml_prediction_away': 42.5, 'ml_prediction_home': 57.5},
            {'away_team': 'Celtics', 'away_team_id': 1610612738, 'home_team': 'Knicks', 'home_team_id': 1610612752, 'commence_time': '8:00 PM EST', 'spread_away': '-7.5', 'total_over': '215.0', 'away_players_out': 0, 'home_players_out': 1, 'ml_prediction_away': 74.0, 'ml_prediction_home': 26.0},
            {'away_team': 'Bulls', 'away_team_id': 1610612741, 'home_team': 'Bucks', 'home_team_id': 1610612749, 'commence_time': '8:30 PM EST', 'spread_away': '+5.5', 'total_over': '232.0', 'away_players_out': 1, 'home_players_out': 2, 'ml_prediction_away': 38.2, 'ml_prediction_home': 61.8},
            {'away_team': 'Nuggets', 'away_team_id': 1610612743, 'home_team': 'Suns', 'home_team_id': 1610612756, 'commence_time': '9:00 PM EST', 'spread_away': '-2.5', 'total_over': '224.5', 'away_players_out': 0, 'home_players_out': 0, 'ml_prediction_away': 55.4, 'ml_prediction_home': 44.6},
            {'away_team': 'Mavericks', 'away_team_id': 1610612742, 'home_team': 'Timberwolves', 'home_team_id': 1610612750, 'commence_time': '10:30 PM EST', 'spread_away': '+1.5', 'total_over': '218.0', 'away_players_out': 1, 'home_players_out': 1, 'ml_prediction_away': 48.9, 'ml_prediction_home': 51.1},
        ]
        df = pd.DataFrame(demo_data)

    # Helper for logo URLs
    def get_logo(tid):
        import re
        try:
            clean_tid = int(re.search(r'\d+', str(tid)).group())
            return f"https://cdn.nba.com/logos/nba/{clean_tid}/primary/L/logo.svg"
        except Exception:
            return "https://cdn.nba.com/logos/nba/1610612747/primary/L/logo.svg"

    # Grid Layout: 3 columns for high density
    cols = st.columns(3)
    
    for i, row in df.iterrows():
        col = cols[i % 3]
        with col:
            st.markdown("<div class='matchup-container'>", unsafe_allow_html=True)
            
            # --- HEADER: TEAMS & LOGOS (COMPACT) ---
            h1, h2, h3 = st.columns([1, 0.5, 1])
            with h1:
                st.image(get_logo(row['away_team_id']), width=40)
                st.markdown(f"<p style='font-size: 0.9rem; font-weight: bold; margin-bottom: 0;'>{row['away_team']}</p>", unsafe_allow_html=True)
            with h2:
                st.markdown("<p style='text-align: center; color: #8b949e; margin-top: 10px;'>@</p>", unsafe_allow_html=True)
            with h3:
                st.markdown("<div style='text-align: right;'>", unsafe_allow_html=True)
                st.image(get_logo(row['home_team_id']), width=40)
                st.markdown(f"<p style='font-size: 0.9rem; font-weight: bold; margin-bottom: 0;'>{row['home_team']}</p>", unsafe_allow_html=True)
                st.markdown("</div>", unsafe_allow_html=True)

            st.caption(f"<p style='text-align: center; font-size: 0.75rem; margin-top: 5px;'>{row.get('commence_time', 'TBD')}</p>", unsafe_allow_html=True)
            
            # --- ODDS (COMPACT) ---
            o1, o2 = st.columns(2)
            with o1:
                st.metric("Spread", f"{row.get('spread_away', 'N/A')}", delta=None, label_visibility="collapsed")
                st.caption(f"Away Spread")
            with o2:
                st.metric("Total", f"{row.get('total_over', 'N/A')}", delta=None, label_visibility="collapsed")
                st.caption(f"O/U Total")

            # --- INJURIES & INSIGHTS ---
            st.markdown("<div style='margin-top: 10px;'>", unsafe_allow_html=True)
            h_inj = int(row.get('home_players_out', 0))
            a_inj = int(row.get('away_players_out', 0))
            
            if h_inj > 0 or a_inj > 0:
                st.markdown(f"<span class='badge badge-red'>{h_inj + a_inj} KEY ABSENCES</span>", unsafe_allow_html=True)
            else:
                st.markdown("<span class='badge badge-blue'>ROSTERS STABLE</span>", unsafe_allow_html=True)
            
            # --- ML PREDICTIONS (ALPHA) ---
            if 'ml_prediction_home' in row and pd.notna(row['ml_prediction_home']):
                st.markdown("<hr style='margin: 10px 0; border-color: #30363d;'>", unsafe_allow_html=True)
                st.markdown("<p style='font-size: 0.8rem; font-weight: bold; color: #8b949e; margin-bottom: 5px; text-transform: uppercase; letter-spacing: 0.5px;'>🤖 ML Win Probability (Alpha)</p>", unsafe_allow_html=True)
                st.progress(float(row['ml_prediction_away']) / 100.0)
                st.markdown(f"<div style='display: flex; justify-content: space-between; font-size: 0.75rem;'><span>{row['away_team']}: {row['ml_prediction_away']}%</span><span>{row['home_team']}: {row['ml_prediction_home']}%</span></div>", unsafe_allow_html=True)

            # Simplified Insight Engine for Grid
            insight = "Market stability optimal."
            if h_inj > 1 and a_inj == 0:
                insight = f"⚠️ {row['home_team']} depth tested."
            elif a_inj > 1 and h_inj == 0:
                insight = f"⚠️ {row['away_team']} core missing."
            elif h_inj > 1 and a_inj > 1:
                insight = "🚨 High volatility roster alert."
            
            st.markdown(f"<div class='insight-box' style='font-size: 0.8rem;'>{insight}</div>", unsafe_allow_html=True)
            st.markdown("</div>", unsafe_allow_html=True)
            
            st.markdown("</div>", unsafe_allow_html=True)
            st.write("") # Spacer

if __name__ == "__main__":
    main()

