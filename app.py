import streamlit as st
import pandas as pd
import boto3
import time
import io

st.set_page_config(page_title="NBA Betting Intelligence Dashboard", page_icon="🏀", layout="wide")
st.title("🏀 NBA Betting Intelligence Dashboard")
st.markdown("A decision-support dashboard for daily NBA Matchups, Injuries, and Odds.")

@st.cache_data(ttl=3600)
def get_daily_slate():
    """Queries the AWS Athena `marts_daily_slate` table via boto3."""
    client = boto3.client('athena', region_name='us-west-2')
    s3_client = boto3.client('s3', region_name='us-west-2')
    
    query = "SELECT * FROM nba_dashboard_db.marts_daily_slate"
    response = client.start_query_execution(
        QueryString=query,
        QueryExecutionContext={'Database': 'nba_dashboard_db'},
        ResultConfiguration={'OutputLocation': 's3://nba-dashboard-athena-results-jhk/streamlit/'}
    )
    
    query_id = response['QueryExecutionId']
    
    with st.spinner("Querying active AWS Athena data lake..."):
        while True:
            status = client.get_query_execution(QueryExecutionId=query_id)
            state = status['QueryExecution']['Status']['State']
            if state in ['SUCCEEDED', 'FAILED', 'CANCELLED']:
                break
            time.sleep(1)
            
    if state == 'SUCCEEDED':
        # Result is saved as CSV in S3 by Athena
        s3_key = f"streamlit/{query_id}.csv"
        obj = s3_client.get_object(Bucket="nba-dashboard-athena-results-jhk", Key=s3_key)
        df = pd.read_csv(io.BytesIO(obj['Body'].read()))
        return df
    else:
        st.error(f"Failed to query Athena: {status['QueryExecution']['Status']['StateChangeReason']}")
        return pd.DataFrame()

def main():
    df = get_daily_slate()
    
    if df.empty:
        st.warning("No games found for today or data is still processing.")
        return

    st.markdown(f"**Last Updated:** {df['scrape_timestamp'].max() if 'scrape_timestamp' in df.columns else 'Today'}")
    
    st.subheader("Today's Slate")
    
    # Display Matchups in cards
    cols = st.columns(3)
    for i, row in df.iterrows():
        col = cols[i % 3]
        with col:
            st.markdown(f"### {row['away_team']} @ {row['home_team']}")
            st.write(f"**Time:** {row.get('commence_time', 'TBD')}")
            
            # Form / Injuries
            st.write(f"🚑 **Injuries (Out/Q):**")
            st.write(f"- {row['home_team']}: {row.get('home_players_out', 0)} / {row.get('home_players_questionable', 0)}")
            st.write(f"- {row['away_team']}: {row.get('away_players_out', 0)} / {row.get('away_players_questionable', 0)}")
            
            # Betting Odds
            st.write(f"📈 **Odds ({row.get('bookmaker', 'Unknown Book')}):**")
            st.write(f"- **Spread:** {row['away_team']} {row.get('spread_away', 'N/A')} | {row['home_team']} {row.get('spread_home', 'N/A')}")
            st.write(f"- **Moneyline:** Away {row.get('moneyline_away', 'N/A')} | Home {row.get('moneyline_home', 'N/A')}")
            st.write(f"- **Total:** {row.get('total_over', 'N/A')}")
            st.divider()
            
    st.subheader("Raw Data View")
    st.dataframe(df)

if __name__ == "__main__":
    main()
