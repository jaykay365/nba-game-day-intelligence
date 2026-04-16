"""
NBA Game Day Intelligence Platform
===================================
Interactive decision-support dashboard for daily NBA matchup analysis.
Integrates real-time betting odds, injury reports, team form metrics,
and ML win probability predictions.

Author: Junghoon Kim
"""
import streamlit as st
import pandas as pd
import numpy as np
import io
import os
import time
import pytz
from datetime import datetime

from config import (
    AWS_REGION, S3_ATHENA_RESULTS, GLUE_DATABASE,
    TEAM_ABBR_TO_ID, TEAM_ABBR_TO_NAME, NBA_TEAMS,
)
from models.win_probability import predict_game, implied_probability_from_moneyline
from data_demo import generate_demo_slate

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="NBA Game Day Intelligence",
    page_icon="🏀",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    /* Dark theme foundation */
    .stApp {
        background: linear-gradient(135deg, #0d1117 0%, #161b22 100%);
        color: #e6edf3;
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #0d1117;
        border-right: 1px solid #21262d;
    }

    /* Metric cards */
    div[data-testid="stMetric"] {
        background-color: #161b22;
        border: 1px solid #30363d;
        padding: 12px 16px;
        border-radius: 12px;
    }
    div[data-testid="stMetricLabel"] { color: #8b949e !important; font-size: 0.75rem !important; }
    div[data-testid="stMetricValue"] { color: #f0f6fc !important; }
    div[data-testid="stMetricDelta"] svg { display: none; }

    /* Matchup card */
    .game-card {
        background: linear-gradient(145deg, #1c2128 0%, #21262d 100%);
        border: 1px solid #30363d;
        border-radius: 16px;
        padding: 20px 24px;
        margin-bottom: 16px;
        transition: all 0.2s ease;
    }
    .game-card:hover {
        border-color: #58a6ff;
        box-shadow: 0 4px 20px rgba(88, 166, 255, 0.1);
        transform: translateY(-1px);
    }

    /* Team name */
    .team-name {
        font-size: 1.1rem;
        font-weight: 700;
        color: #f0f6fc;
        line-height: 1.2;
    }
    .team-abbr {
        font-size: 0.75rem;
        color: #8b949e;
        font-weight: 600;
        letter-spacing: 1px;
    }

    /* Badges */
    .badge {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 20px;
        font-size: 0.7rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .badge-red { background: rgba(248, 81, 73, 0.2); color: #f85149; border: 1px solid rgba(248, 81, 73, 0.3); }
    .badge-green { background: rgba(63, 185, 80, 0.2); color: #3fb950; border: 1px solid rgba(63, 185, 80, 0.3); }
    .badge-yellow { background: rgba(210, 153, 34, 0.2); color: #d29922; border: 1px solid rgba(210, 153, 34, 0.3); }
    .badge-blue { background: rgba(88, 166, 255, 0.15); color: #58a6ff; border: 1px solid rgba(88, 166, 255, 0.25); }
    .badge-purple { background: rgba(188, 140, 255, 0.15); color: #bc8cff; border: 1px solid rgba(188, 140, 255, 0.25); }

    /* Probability bar */
    .prob-bar-container {
        background: #21262d;
        border-radius: 8px;
        height: 28px;
        overflow: hidden;
        display: flex;
        margin: 8px 0;
        border: 1px solid #30363d;
    }
    .prob-bar-away {
        background: linear-gradient(90deg, #1f6feb, #388bfd);
        height: 100%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 0.75rem;
        font-weight: 700;
        color: white;
        transition: width 0.5s ease;
    }
    .prob-bar-home {
        background: linear-gradient(90deg, #da3633, #f85149);
        height: 100%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 0.75rem;
        font-weight: 700;
        color: white;
        flex: 1;
    }

    /* Stat line */
    .stat-label { color: #8b949e; font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 2px; }
    .stat-value { color: #f0f6fc; font-size: 1.1rem; font-weight: 700; }
    .stat-box {
        text-align: center;
        padding: 8px;
        background: #0d1117;
        border-radius: 8px;
        border: 1px solid #21262d;
    }

    /* Insight box */
    .insight-box {
        background: rgba(88, 166, 255, 0.08);
        border-left: 3px solid #58a6ff;
        padding: 10px 14px;
        border-radius: 0 8px 8px 0;
        margin-top: 10px;
        font-size: 0.82rem;
        color: #c9d1d9;
    }
    .edge-box {
        background: rgba(63, 185, 80, 0.08);
        border-left: 3px solid #3fb950;
        padding: 10px 14px;
        border-radius: 0 8px 8px 0;
        margin-top: 8px;
        font-size: 0.82rem;
        color: #c9d1d9;
    }

    /* Section headers */
    .section-header {
        font-size: 0.8rem;
        font-weight: 700;
        color: #8b949e;
        text-transform: uppercase;
        letter-spacing: 1px;
        margin: 12px 0 6px 0;
        padding-bottom: 4px;
        border-bottom: 1px solid #21262d;
    }

    /* Hide default Streamlit elements for cleaner look */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    .stDeployButton {display: none;}

    /* Tabs styling */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background-color: #0d1117;
        border-radius: 12px;
        padding: 4px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px;
        color: #8b949e;
        font-weight: 600;
    }
    .stTabs [aria-selected="true"] {
        background-color: #21262d !important;
        color: #f0f6fc !important;
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def _logo_url(team_id):
    """NBA CDN logo URL for a given team ID."""
    try:
        tid = int(team_id)
    except (ValueError, TypeError):
        tid = 1610612747  # fallback to LAL
    return f"https://cdn.nba.com/logos/nba/{tid}/primary/L/logo.svg"


@st.cache_data(ttl=600)
def load_live_data():
    """Try to load from AWS Athena; return None on failure."""
    try:
        import boto3
        client = boto3.client("athena", region_name=AWS_REGION)
        s3_client = boto3.client("s3", region_name=AWS_REGION)

        est = pytz.timezone("US/Eastern")
        today_str = datetime.now(est).strftime("%Y-%m-%d")

        query = f"SELECT * FROM {GLUE_DATABASE}.marts_daily_slate WHERE game_date = DATE '{today_str}'"
        response = client.start_query_execution(
            QueryString=query,
            QueryExecutionContext={"Database": GLUE_DATABASE},
            ResultConfiguration={"OutputLocation": f"s3://{S3_ATHENA_RESULTS}/streamlit/"},
        )
        query_id = response["QueryExecutionId"]

        for _ in range(30):
            status = client.get_query_execution(QueryExecutionId=query_id)
            state = status["QueryExecution"]["Status"]["State"]
            if state == "SUCCEEDED":
                s3_key = f"streamlit/{query_id}.csv"
                obj = s3_client.get_object(Bucket=S3_ATHENA_RESULTS, Key=s3_key)
                df = pd.read_csv(io.BytesIO(obj["Body"].read()))
                if not df.empty:
                    return df
                return None
            if state in ("FAILED", "CANCELLED"):
                return None
            time.sleep(1)
    except Exception:
        return None
    return None


def load_data():
    """Load data from Athena or fall back to demo data."""
    live = load_live_data()
    if live is not None:
        return live, False

    demo = generate_demo_slate(n_games=7)
    return demo, True


def enrich_with_predictions(data, is_demo: bool):
    """Run ML predictions on each game and return enriched list of dicts."""
    if is_demo:
        games_df = data["games"]
        odds_df = data["odds"]
        injuries_df = data["injuries"]
        form_df = data["form"]

        enriched = []
        for _, g in games_df.iterrows():
            row = dict(g)
            # Attach odds
            odds_row = odds_df[
                (odds_df["home_team"] == g["home_team"]) & (odds_df["away_team"] == g["away_team"])
            ]
            if not odds_row.empty:
                o = odds_row.iloc[0]
                row.update({
                    "moneyline_home": o["moneyline_home"],
                    "moneyline_away": o["moneyline_away"],
                    "spread_home": o["spread_home"],
                    "spread_away": o["spread_away"],
                    "total_over": o["total_over"],
                    "bookmaker": o["bookmaker"],
                    "commence_time": o["commence_time"],
                })

            # Attach form
            home_form = form_df[form_df["team_abbr"] == g["home_abbr"]]
            away_form = form_df[form_df["team_abbr"] == g["away_abbr"]]
            if not home_form.empty:
                hf = home_form.iloc[0]
                row.update({
                    "home_last5_w": int(hf["last5_w"]), "home_last5_l": int(hf["last5_l"]),
                    "home_last5_pts_for": hf["last5_pts_for"], "home_last5_pts_against": hf["last5_pts_against"],
                    "home_last5_net_rtg": hf["last5_net_rtg"],
                    "home_off_rtg": hf.get("off_rtg", 0), "home_def_rtg": hf.get("def_rtg", 0),
                })
            if not away_form.empty:
                af = away_form.iloc[0]
                row.update({
                    "away_last5_w": int(af["last5_w"]), "away_last5_l": int(af["last5_l"]),
                    "away_last5_pts_for": af["last5_pts_for"], "away_last5_pts_against": af["last5_pts_against"],
                    "away_last5_net_rtg": af["last5_net_rtg"],
                    "away_off_rtg": af.get("off_rtg", 0), "away_def_rtg": af.get("def_rtg", 0),
                })

            # Attach injuries
            home_inj = injuries_df[injuries_df["team_abbr"] == g["home_abbr"]]
            away_inj = injuries_df[injuries_df["team_abbr"] == g["away_abbr"]]
            row["home_players_out"] = int(home_inj[home_inj["injury_status"].str.lower() == "out"].shape[0])
            row["home_players_questionable"] = int(home_inj[home_inj["injury_status"].str.lower().isin(["questionable", "doubtful"])].shape[0])
            row["away_players_out"] = int(away_inj[away_inj["injury_status"].str.lower() == "out"].shape[0])
            row["away_players_questionable"] = int(away_inj[away_inj["injury_status"].str.lower().isin(["questionable", "doubtful"])].shape[0])
            row["home_injuries"] = home_inj.to_dict("records")
            row["away_injuries"] = away_inj.to_dict("records")

            enriched.append(row)
    else:
        # Live data from Athena — already joined
        enriched = []
        for _, row in data.iterrows():
            r = dict(row)
            r["home_abbr"] = r.get("home_team_abbr", "")
            r["away_abbr"] = r.get("away_team_abbr", "")
            r["home_team"] = TEAM_ABBR_TO_NAME.get(r["home_abbr"], r["home_abbr"])
            r["away_team"] = TEAM_ABBR_TO_NAME.get(r["away_abbr"], r["away_abbr"])
            r["home_team_id"] = TEAM_ABBR_TO_ID.get(r["home_abbr"], 0)
            r["away_team_id"] = TEAM_ABBR_TO_ID.get(r["away_abbr"], 0)
            r.setdefault("home_injuries", [])
            r.setdefault("away_injuries", [])
            enriched.append(r)

    # Run ML predictions
    for row in enriched:
        pred = predict_game(
            spread_away=row.get("spread_away"),
            ml_home=row.get("moneyline_home"),
            ml_away=row.get("moneyline_away"),
            home_last5_w=row.get("home_last5_w", 2),
            home_last5_net_rtg=row.get("home_last5_net_rtg", 0),
            away_last5_w=row.get("away_last5_w", 2),
            away_last5_net_rtg=row.get("away_last5_net_rtg", 0),
            home_players_out=row.get("home_players_out", 0),
            home_players_questionable=row.get("home_players_questionable", 0),
            away_players_out=row.get("away_players_out", 0),
            away_players_questionable=row.get("away_players_questionable", 0),
        )
        row["ml_home_pct"] = pred["home_win_pct"]
        row["ml_away_pct"] = pred["away_win_pct"]
        row["ml_confidence"] = pred["confidence"]
        row["ml_signals"] = pred["signals"]
        row["ml_edge"] = pred["edge"]

    return enriched


# ---------------------------------------------------------------------------
# UI Components
# ---------------------------------------------------------------------------
def render_sidebar(games, is_demo, demo_data):
    """Render sidebar with data source info and filters."""
    with st.sidebar:
        st.markdown("### 🏀 NBA Intelligence")
        est = pytz.timezone("US/Eastern")
        st.caption(datetime.now(est).strftime("%A, %B %d, %Y"))

        if is_demo:
            st.info("**Demo Mode** — Showing simulated data for portfolio review. Connect AWS credentials for live data.", icon="📊")
        else:
            st.success("**Live** — Connected to AWS Athena", icon="🟢")

        st.markdown("---")
        st.markdown("##### Quick Stats")
        n_games = len(games)
        total_injuries = sum(g.get("home_players_out", 0) + g.get("away_players_out", 0) for g in games)
        edges = sum(1 for g in games if g.get("ml_edge"))

        c1, c2, c3 = st.columns(3)
        c1.metric("Games", n_games)
        c2.metric("Injuries", total_injuries)
        c3.metric("Edges", edges)

        st.markdown("---")
        st.markdown("##### About")
        st.markdown(
            "End-to-end data pipeline: **Python ETL** → **AWS S3/Athena** → "
            "**dbt** transformations → **ML predictions** → **Streamlit UI**"
        )
        st.markdown("---")
        st.caption("Built by Junghoon Kim")
        st.caption("[GitHub](https://github.com/jaykay365) · [LinkedIn](https://www.linkedin.com/in/junghoon-kim-07809b217/)")

    return games


def render_game_card(g, expanded=False):
    """Render a single game matchup card."""
    home = g.get("home_team", "Home")
    away = g.get("away_team", "Away")
    home_abbr = g.get("home_abbr", "")
    away_abbr = g.get("away_abbr", "")
    home_id = g.get("home_team_id", 0)
    away_id = g.get("away_team_id", 0)
    tip = g.get("game_status", "TBD")

    st.markdown("<div class='game-card'>", unsafe_allow_html=True)

    # Header: team logos + names + tip time
    h1, h2, h3 = st.columns([5, 2, 5])
    with h1:
        c1, c2 = st.columns([1, 3])
        with c1:
            st.image(_logo_url(away_id), width=48)
        with c2:
            st.markdown(f"<div class='team-name'>{away}</div><div class='team-abbr'>{away_abbr}</div>", unsafe_allow_html=True)
    with h2:
        st.markdown(
            f"<div style='text-align:center; padding-top:8px;'>"
            f"<div style='color:#8b949e; font-size:0.7rem; text-transform:uppercase; letter-spacing:1px;'>vs</div>"
            f"<div style='color:#58a6ff; font-size:0.75rem; font-weight:600; margin-top:2px;'>{tip}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    with h3:
        c1, c2 = st.columns([1, 3])
        with c1:
            st.image(_logo_url(home_id), width=48)
        with c2:
            st.markdown(f"<div class='team-name'>{home}</div><div class='team-abbr'>{home_abbr} · HOME</div>", unsafe_allow_html=True)

    # ML Win Probability bar
    away_pct = g.get("ml_away_pct", 50)
    home_pct = g.get("ml_home_pct", 50)
    st.markdown(
        f"<div class='section-header'>ML Win Probability</div>"
        f"<div class='prob-bar-container'>"
        f"<div class='prob-bar-away' style='width:{away_pct}%;'>{away_abbr} {away_pct}%</div>"
        f"<div class='prob-bar-home'>{home_abbr} {home_pct}%</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    # Odds + Form row
    st.markdown("<div class='section-header'>Betting Lines & Form</div>", unsafe_allow_html=True)
    s1, s2, s3, s4, s5, s6 = st.columns(6)

    with s1:
        spread = g.get("spread_away", "N/A")
        spread_display = f"{spread:+.1f}" if isinstance(spread, (int, float)) and not pd.isna(spread) else "N/A"
        st.markdown(f"<div class='stat-box'><div class='stat-label'>Spread</div><div class='stat-value'>{spread_display}</div></div>", unsafe_allow_html=True)
    with s2:
        total = g.get("total_over", "N/A")
        total_display = f"{total:.1f}" if isinstance(total, (int, float)) and not pd.isna(total) else "N/A"
        st.markdown(f"<div class='stat-box'><div class='stat-label'>O/U</div><div class='stat-value'>{total_display}</div></div>", unsafe_allow_html=True)
    with s3:
        ml_a = g.get("moneyline_away", "N/A")
        ml_display = f"{int(ml_a):+d}" if isinstance(ml_a, (int, float)) and not pd.isna(ml_a) else "N/A"
        st.markdown(f"<div class='stat-box'><div class='stat-label'>{away_abbr} ML</div><div class='stat-value'>{ml_display}</div></div>", unsafe_allow_html=True)
    with s4:
        ml_h = g.get("moneyline_home", "N/A")
        ml_display = f"{int(ml_h):+d}" if isinstance(ml_h, (int, float)) and not pd.isna(ml_h) else "N/A"
        st.markdown(f"<div class='stat-box'><div class='stat-label'>{home_abbr} ML</div><div class='stat-value'>{ml_display}</div></div>", unsafe_allow_html=True)
    with s5:
        aw = g.get("away_last5_w", "-")
        al = g.get("away_last5_l", "-")
        st.markdown(f"<div class='stat-box'><div class='stat-label'>{away_abbr} L5</div><div class='stat-value'>{aw}-{al}</div></div>", unsafe_allow_html=True)
    with s6:
        hw = g.get("home_last5_w", "-")
        hl = g.get("home_last5_l", "-")
        st.markdown(f"<div class='stat-box'><div class='stat-label'>{home_abbr} L5</div><div class='stat-value'>{hw}-{hl}</div></div>", unsafe_allow_html=True)

    # Injury + Edge insights
    col_left, col_right = st.columns(2)

    with col_left:
        h_out = g.get("home_players_out", 0)
        a_out = g.get("away_players_out", 0)
        h_q = g.get("home_players_questionable", 0)
        a_q = g.get("away_players_questionable", 0)
        total_issues = h_out + a_out + h_q + a_q

        if total_issues == 0:
            st.markdown("<span class='badge badge-green'>ALL CLEAR</span>", unsafe_allow_html=True)
        elif h_out + a_out > 2:
            st.markdown(f"<span class='badge badge-red'>{h_out + a_out} OUT · {h_q + a_q} GTD</span>", unsafe_allow_html=True)
        else:
            st.markdown(f"<span class='badge badge-yellow'>{h_out + a_out} OUT · {h_q + a_q} GTD</span>", unsafe_allow_html=True)

    with col_right:
        edge = g.get("ml_edge")
        if edge:
            direction_team = home_abbr if edge["direction"] == "home" else away_abbr
            st.markdown(
                f"<span class='badge badge-purple'>{edge['label']} Edge: {direction_team} +{edge['magnitude']}%</span>",
                unsafe_allow_html=True,
            )

    # Insight engine
    insight = _generate_insight(g)
    if insight:
        st.markdown(f"<div class='insight-box'>{insight}</div>", unsafe_allow_html=True)

    st.markdown("</div>", unsafe_allow_html=True)


def _generate_insight(g):
    """Generate a natural-language insight for a game based on data signals."""
    parts = []
    home = g.get("home_abbr", "Home")
    away = g.get("away_abbr", "Away")

    # Form-based insights
    home_w = g.get("home_last5_w", 0)
    away_w = g.get("away_last5_w", 0)
    home_net = g.get("home_last5_net_rtg", 0)
    away_net = g.get("away_last5_net_rtg", 0)

    if isinstance(home_w, (int, float)) and isinstance(away_w, (int, float)):
        if home_w >= 4 and away_w <= 1:
            parts.append(f"🔥 {home} on a hot streak ({int(home_w)}-{5-int(home_w)} L5) vs struggling {away}")
        elif away_w >= 4 and home_w <= 1:
            parts.append(f"🔥 {away} riding momentum ({int(away_w)}-{5-int(away_w)} L5) into a tough road spot")
        elif home_w >= 4:
            parts.append(f"📈 {home} rolling at home ({int(home_w)}-{5-int(home_w)} L5)")

    # Injury impact
    h_out = g.get("home_players_out", 0)
    a_out = g.get("away_players_out", 0)
    if h_out >= 2 and a_out == 0:
        parts.append(f"⚠️ {home} missing {h_out} players — depth severely tested")
    elif a_out >= 2 and h_out == 0:
        parts.append(f"⚠️ {away} shorthanded with {a_out} players out on the road")
    elif h_out >= 2 and a_out >= 2:
        parts.append("🚨 Both teams dealing with significant injuries — high variance game")

    # Spread vs form mismatch
    spread = g.get("spread_away")
    if isinstance(spread, (int, float)) and not pd.isna(spread) and isinstance(home_net, (int, float)) and isinstance(away_net, (int, float)):
        if spread < -3 and away_net > home_net + 3:
            parts.append(f"📊 {away} favored but {home} has better recent net rating — potential value")
        elif spread > 3 and home_net > away_net + 3:
            parts.append(f"📊 {home} favored and backed by strong form differential")

    # Edge detection
    edge = g.get("ml_edge")
    if edge and edge["label"] == "Strong":
        direction = g.get("home_team") if edge["direction"] == "home" else g.get("away_team")
        parts.append(f"💡 Model identifies {edge['magnitude']}% edge on {direction}")

    return " · ".join(parts[:2]) if parts else None


# ---------------------------------------------------------------------------
# Tab: Game Center
# ---------------------------------------------------------------------------
def tab_game_center(games):
    """Main game cards view."""
    for g in games:
        render_game_card(g)


# ---------------------------------------------------------------------------
# Tab: Betting Analytics
# ---------------------------------------------------------------------------
def tab_betting_analytics(games):
    """Detailed betting analysis view."""
    st.markdown("#### Market Overview")

    # Summary table
    table_data = []
    for g in games:
        away = g.get("away_abbr", "")
        home = g.get("home_abbr", "")
        spread = g.get("spread_away")
        spread_str = f"{spread:+.1f}" if isinstance(spread, (int, float)) and not pd.isna(spread) else "N/A"
        total = g.get("total_over")
        total_str = f"{total:.1f}" if isinstance(total, (int, float)) and not pd.isna(total) else "N/A"
        ml_a = g.get("moneyline_away")
        ml_h = g.get("moneyline_home")
        ml_a_str = f"{int(ml_a):+d}" if isinstance(ml_a, (int, float)) and not pd.isna(ml_a) else "N/A"
        ml_h_str = f"{int(ml_h):+d}" if isinstance(ml_h, (int, float)) and not pd.isna(ml_h) else "N/A"

        implied_home = implied_probability_from_moneyline(ml_h) * 100 if isinstance(ml_h, (int, float)) else 50
        model_home = g.get("ml_home_pct", 50)
        diff = model_home - implied_home

        table_data.append({
            "Matchup": f"{away} @ {home}",
            "Spread": spread_str,
            "O/U": total_str,
            f"{away} ML": ml_a_str,
            f"{home} ML": ml_h_str,
            "Implied %": f"{implied_home:.1f}%",
            "Model %": f"{model_home:.1f}%",
            "Edge": f"{diff:+.1f}%",
        })

    if table_data:
        df = pd.DataFrame(table_data)
        st.dataframe(df, use_container_width=True, hide_index=True)

    # Spread vs Model chart
    st.markdown("#### Spread vs Model Win Probability")
    chart_data = []
    for g in games:
        spread = g.get("spread_away")
        if isinstance(spread, (int, float)) and not pd.isna(spread):
            chart_data.append({
                "Game": f"{g.get('away_abbr', '')} @ {g.get('home_abbr', '')}",
                "Home Win % (Model)": g.get("ml_home_pct", 50),
                "Home Win % (Market)": implied_probability_from_moneyline(g.get("moneyline_home")) * 100,
            })
    if chart_data:
        chart_df = pd.DataFrame(chart_data).set_index("Game")
        st.bar_chart(chart_df, color=["#1f6feb", "#da3633"])

    # Edge detection
    st.markdown("#### Edge Detection")
    edges = [g for g in games if g.get("ml_edge")]
    if edges:
        for g in edges:
            edge = g["ml_edge"]
            direction_team = g.get("home_team") if edge["direction"] == "home" else g.get("away_team")
            matchup = f"{g.get('away_abbr')} @ {g.get('home_abbr')}"
            confidence = g.get("ml_confidence", 0)
            st.markdown(
                f"<div class='edge-box'>"
                f"<strong>{matchup}</strong> — {edge['label']} edge on <strong>{direction_team}</strong> "
                f"(+{edge['magnitude']}% vs market, confidence: {confidence:.1%})"
                f"</div>",
                unsafe_allow_html=True,
            )
    else:
        st.info("No significant edges detected in today's slate. Market is well-calibrated.")


# ---------------------------------------------------------------------------
# Tab: Injury Impact
# ---------------------------------------------------------------------------
def tab_injury_impact(games, is_demo, demo_data):
    """Injury analysis view."""
    st.markdown("#### Injury Report")

    if is_demo:
        injuries_df = demo_data["injuries"]
    else:
        st.info("Detailed injury breakdown available in demo mode. Live mode shows aggregated counts from the data warehouse.")
        injuries_df = None

    for g in games:
        home = g.get("home_abbr", "")
        away = g.get("away_abbr", "")
        h_out = g.get("home_players_out", 0)
        a_out = g.get("away_players_out", 0)
        h_q = g.get("home_players_questionable", 0)
        a_q = g.get("away_players_questionable", 0)

        if h_out + a_out + h_q + a_q == 0:
            continue

        with st.expander(f"{away} @ {home} — {h_out + a_out} Out, {h_q + a_q} Questionable", expanded=True):
            col1, col2 = st.columns(2)
            for col, team_abbr, label in [(col1, away, "Away"), (col2, home, "Home")]:
                with col:
                    st.markdown(f"**{TEAM_ABBR_TO_NAME.get(team_abbr, team_abbr)}**")
                    team_injuries = g.get(f"{label.lower()}_injuries", [])
                    if team_injuries:
                        for inj in team_injuries:
                            status = inj.get("injury_status", "Unknown")
                            badge_class = "badge-red" if status.lower() == "out" else "badge-yellow"
                            st.markdown(
                                f"<span class='badge {badge_class}'>{status}</span> "
                                f"**{inj.get('player_name', 'Unknown')}** ({inj.get('position', '')}) "
                                f"— {inj.get('injury_description', inj.get('injury_updated_date', ''))}",
                                unsafe_allow_html=True,
                            )
                    elif injuries_df is not None:
                        team_inj = injuries_df[injuries_df["team_abbr"] == team_abbr]
                        if not team_inj.empty:
                            for _, inj in team_inj.iterrows():
                                status = inj.get("injury_status", "Unknown")
                                badge_class = "badge-red" if status.lower() == "out" else "badge-yellow"
                                st.markdown(
                                    f"<span class='badge {badge_class}'>{status}</span> "
                                    f"**{inj.get('player_name', 'Unknown')}** ({inj.get('position', '')})",
                                    unsafe_allow_html=True,
                                )
                        else:
                            st.markdown("*No injuries reported*")
                    else:
                        out_count = g.get(f"{label.lower()}_players_out", 0)
                        q_count = g.get(f"{label.lower()}_players_questionable", 0)
                        if out_count or q_count:
                            st.markdown(f"{out_count} out, {q_count} questionable")
                        else:
                            st.markdown("*No injuries reported*")


# ---------------------------------------------------------------------------
# Tab: Team Form
# ---------------------------------------------------------------------------
def tab_team_form(games, is_demo, demo_data):
    """Team form and performance metrics view."""
    st.markdown("#### Last 5 Games Performance")

    form_data = []
    for g in games:
        for side in ["home", "away"]:
            abbr = g.get(f"{side}_abbr", "")
            form_data.append({
                "Team": TEAM_ABBR_TO_NAME.get(abbr, abbr),
                "Abbr": abbr,
                "W-L": f"{g.get(f'{side}_last5_w', '-')}-{g.get(f'{side}_last5_l', '-')}",
                "PPG": g.get(f"{side}_last5_pts_for", "-"),
                "Opp PPG": g.get(f"{side}_last5_pts_against", "-"),
                "Net Rtg": g.get(f"{side}_last5_net_rtg", "-"),
                "Off Rtg": g.get(f"{side}_off_rtg", "-"),
                "Def Rtg": g.get(f"{side}_def_rtg", "-"),
                "Players Out": g.get(f"{side}_players_out", 0),
            })

    # Deduplicate teams
    seen = set()
    unique_form = []
    for f in form_data:
        if f["Abbr"] not in seen:
            seen.add(f["Abbr"])
            unique_form.append(f)

    if unique_form:
        df = pd.DataFrame(unique_form).drop(columns=["Abbr"])
        st.dataframe(df, use_container_width=True, hide_index=True)

    # Net rating comparison chart
    st.markdown("#### Net Rating Comparison (L5)")
    chart_data = []
    for f in unique_form:
        net = f.get("Net Rtg")
        if isinstance(net, (int, float)):
            chart_data.append({"Team": f["Abbr"], "Net Rating": float(net)})
    if chart_data:
        chart_df = pd.DataFrame(chart_data).set_index("Team").sort_values("Net Rating", ascending=True)
        st.bar_chart(chart_df, color="#58a6ff")


# ---------------------------------------------------------------------------
# Tab: Model Details
# ---------------------------------------------------------------------------
def tab_model_details(games):
    """ML model methodology and signal breakdown."""
    st.markdown("#### Model Architecture")
    st.markdown("""
    The win probability model combines three signal layers:

    1. **Spread-Based Probability** (weight: 65%) — A logistic function calibrated on historical
       NBA spread-outcome data. Vegas spreads are the single strongest predictor of game outcomes.

    2. **Moneyline Implied Probability** (weight: 35%) — Normalized vig-free probabilities from
       DraftKings moneyline odds, blended with the spread signal for robustness.

    3. **Form & Injury Adjustments** (additive: +/- 10% max) — Recent team momentum (last 5 games
       W-L and net rating) and injury impact (players out/questionable) create adjustments to the
       market-derived base probability.

    The model identifies **edges** when its adjusted probability diverges from the raw market
    implied probability by more than 3%.
    """)

    st.markdown("#### Signal Breakdown by Game")
    for g in games:
        matchup = f"{g.get('away_abbr', '')} @ {g.get('home_abbr', '')}"
        signals = g.get("ml_signals", {})

        with st.expander(f"{matchup} — Model: {g.get('ml_home_pct', 50)}% home"):
            s1, s2, s3 = st.columns(3)
            with s1:
                spread_sig = signals.get("spread", 0.5)
                st.metric("Spread Signal", f"{spread_sig:.1%}", label_visibility="visible")
            with s2:
                ml_sig = signals.get("moneyline", 0.5)
                st.metric("ML Signal", f"{ml_sig:.1%}", label_visibility="visible")
            with s3:
                form_adj = signals.get("form_adjustment", 0)
                delta_color = "normal" if form_adj >= 0 else "inverse"
                st.metric("Form Adj", f"{form_adj:+.1%}", delta=f"{form_adj:+.1%}", delta_color=delta_color)

            confidence = g.get("ml_confidence", 0)
            conf_label = "High" if confidence > 0.3 else "Medium" if confidence > 0.15 else "Low"
            st.markdown(f"**Confidence**: {confidence:.1%} ({conf_label})")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    data, is_demo = load_data()

    if is_demo:
        demo_data = data
        games = enrich_with_predictions(data, is_demo=True)
    else:
        demo_data = None
        games = enrich_with_predictions(data, is_demo=False)

    if not games:
        st.warning("No games scheduled today. Check back tomorrow!")
        return

    render_sidebar(games, is_demo, demo_data)

    # Header
    est = pytz.timezone("US/Eastern")
    today_display = datetime.now(est).strftime("%A, %B %d")
    st.markdown(
        f"<h1 style='margin-bottom:0;'>🏀 Game Day Intelligence</h1>"
        f"<p style='color:#8b949e; font-size:1rem; margin-top:4px;'>{today_display} · {len(games)} Games · Powered by ML + Real-Time Data</p>",
        unsafe_allow_html=True,
    )

    # Tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🎯 Game Center",
        "📊 Betting Analytics",
        "🏥 Injury Impact",
        "📈 Team Form",
        "🤖 Model Details",
    ])

    with tab1:
        tab_game_center(games)
    with tab2:
        tab_betting_analytics(games)
    with tab3:
        tab_injury_impact(games, is_demo, demo_data)
    with tab4:
        tab_team_form(games, is_demo, demo_data)
    with tab5:
        tab_model_details(games)


if __name__ == "__main__":
    main()
