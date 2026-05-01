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
import plotly.graph_objects as go
import plotly.express as px
import io
import os
import time
import pytz
from datetime import datetime

from config import (
    AWS_REGION, S3_ATHENA_RESULTS, GLUE_DATABASE,
    TEAM_ABBR_TO_ID, TEAM_ABBR_TO_NAME,
    RAW_DIR, DATA_MODE,
)
from models.win_probability import predict_game, implied_probability_from_moneyline
from data_demo import generate_demo_slate

# ---------------------------------------------------------------------------
# Page config — theme is set via .streamlit/config.toml
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="NBA Game Day Intelligence",
    page_icon="🏀",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------------
# Minimal CSS — only layout tweaks that config.toml can't handle
# ---------------------------------------------------------------------------
st.markdown("""
<style>
  /* Hide sidebar and its toggle arrow */
  section[data-testid="stSidebar"],
  [data-testid="collapsedControl"] { display: none !important; }

  /* Tighten top padding */
  .block-container { padding-top: 1.2rem !important; max-width: 1400px; }

  /* ── Top header ── */
  .top-bar {
    display: flex; align-items: center; justify-content: space-between;
    padding: 14px 28px;
    background: #161b22;
    border: 1px solid #21262d;
    border-radius: 14px;
    margin-bottom: 28px;
  }
  .top-title   { font-size: 1.2rem; font-weight: 800; color: #f0f6fc; }
  .top-date    { font-size: 1.1rem; font-weight: 700; color: #f0f6fc; text-align: center; }
  .top-sub     { font-size: 0.72rem; color: #8b949e; text-align: center; margin-top: 3px; }

  /* Source pill */
  .pill { display: inline-block; padding: 5px 14px; border-radius: 20px;
          font-size: 0.7rem; font-weight: 700; letter-spacing: .5px; text-transform: uppercase; }
  .pill-live   { background: rgba(63,185,80,.15);  color: #3fb950; border: 1px solid rgba(63,185,80,.35); }
  .pill-local  { background: rgba(210,153,34,.15); color: #d29922; border: 1px solid rgba(210,153,34,.35); }
  .pill-demo   { background: rgba(88,166,255,.15); color: #58a6ff; border: 1px solid rgba(88,166,255,.35); }

  /* ── Game card ── */
  .card {
    background: #161b22;
    border: 1px solid #21262d;
    border-radius: 16px;
    padding: 20px 20px 14px 20px;
    margin-bottom: 20px;
    transition: border-color .2s;
  }
  .card:hover { border-color: #30363d; }

  /* Team display */
  .team-abbr  { font-size: 1.6rem; font-weight: 900; color: #f0f6fc; line-height: 1; }
  .team-city  { font-size: 0.68rem; color: #8b949e; margin-top: 3px; }
  .home-tag   { font-size: 0.58rem; font-weight: 700; color: #58a6ff;
                text-transform: uppercase; letter-spacing: .5px; margin-top: 2px; }
  .vs-col     { text-align: center; }
  .at-sign    { font-size: 0.7rem; font-weight: 700; color: #484f58;
                text-transform: uppercase; letter-spacing: 1px; }
  .tip-time   { font-size: 0.82rem; font-weight: 600; color: #8b949e; margin-top: 4px; }

  /* Stat pill */
  .sp {
    background: #0d1117; border: 1px solid #21262d; border-radius: 9px;
    padding: 8px 10px; text-align: center; flex: 1;
  }
  .sp-label { font-size: 0.6rem; color: #484f58; text-transform: uppercase; letter-spacing: .4px; }
  .sp-val   { font-size: 1rem; font-weight: 800; color: #f0f6fc; margin-top: 2px; }

  /* Badges */
  .badge { display: inline-block; padding: 3px 10px; border-radius: 20px;
           font-size: 0.63rem; font-weight: 700; text-transform: uppercase; letter-spacing: .5px; }
  .b-green  { background: rgba(63,185,80,.15);   color: #3fb950; border: 1px solid rgba(63,185,80,.3); }
  .b-red    { background: rgba(248,81,73,.15);   color: #f85149; border: 1px solid rgba(248,81,73,.3); }
  .b-yellow { background: rgba(210,153,34,.15);  color: #d29922; border: 1px solid rgba(210,153,34,.3); }
  .b-purple { background: rgba(188,140,255,.15); color: #bc8cff; border: 1px solid rgba(188,140,255,.3); }
  .b-blue   { background: rgba(88,166,255,.15);  color: #58a6ff; border: 1px solid rgba(88,166,255,.3); }

  /* Insight strip */
  .insight {
    background: rgba(88,166,255,.06); border-left: 3px solid #58a6ff;
    padding: 8px 13px; border-radius: 0 8px 8px 0;
    font-size: 0.78rem; color: #c9d1d9; margin-top: 10px;
  }
  .edge-strip {
    background: rgba(63,185,80,.07); border-left: 3px solid #3fb950;
    padding: 8px 13px; border-radius: 0 8px 8px 0;
    font-size: 0.78rem; color: #c9d1d9; margin-top: 6px;
  }

  /* Divider inside card */
  .card-divider { border-top: 1px solid #21262d; margin: 12px 0 10px 0; }

  /* Section micro-label */
  .sec { font-size: 0.62rem; font-weight: 700; color: #484f58;
         text-transform: uppercase; letter-spacing: .8px; margin: 10px 0 6px 0; }

  /* Tabs */
  .stTabs [data-baseweb="tab-list"] {
    gap: 3px; background: #0d1117; border-radius: 10px;
    padding: 3px; border: 1px solid #21262d;
  }
  .stTabs [data-baseweb="tab"] {
    border-radius: 7px; color: #8b949e;
    font-size: 0.78rem; font-weight: 600; padding: 5px 14px;
  }
  .stTabs [aria-selected="true"] {
    background: #21262d !important; color: #f0f6fc !important;
  }

  /* Metrics */
  div[data-testid="stMetric"] {
    background: #0d1117 !important; border: 1px solid #21262d !important;
    padding: 10px 14px !important; border-radius: 10px !important;
  }
  div[data-testid="stMetricLabel"] { color: #8b949e !important; font-size: 0.68rem !important; }
  div[data-testid="stMetricValue"] { color: #f0f6fc !important; }
  div[data-testid="stMetricDelta"] svg { display: none !important; }

  /* Hide Streamlit chrome */
  #MainMenu, footer, .stDeployButton { visibility: hidden; }
</style>
""", unsafe_allow_html=True)


# ── Plotly dark template ────────────────────────────────────────────────────
# Shared base — only bgcolor + font; each chart adds its own axis config
_PLOTLY_BASE = dict(
    paper_bgcolor="#161b22",
    plot_bgcolor="#0d1117",
    font=dict(color="#c9d1d9", family="Inter, system-ui, sans-serif", size=12),
)
_AXIS = dict(gridcolor="#21262d", zerolinecolor="#21262d", tickfont=dict(size=11))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _logo(team_id, width=44):
    try:
        tid = int(team_id)
    except (ValueError, TypeError):
        tid = 1610612747
    st.image(f"https://cdn.nba.com/logos/nba/{tid}/primary/L/logo.svg", width=width)


def _fmt_spread(v):
    return f"{v:+.1f}" if isinstance(v, (int, float)) and not pd.isna(v) else "—"

def _fmt_ml(v):
    return f"{int(v):+d}" if isinstance(v, (int, float)) and not pd.isna(v) else "—"

def _fmt_total(v):
    return f"{v:.1f}" if isinstance(v, (int, float)) and not pd.isna(v) else "—"

def _fmt_net(v):
    return f"{v:+.1f}" if isinstance(v, (int, float)) else "—"


def _generate_insight(g):
    parts = []
    home, away = g.get("home_abbr", ""), g.get("away_abbr", "")
    hw = g.get("home_last5_w", 0);  aw = g.get("away_last5_w", 0)
    hn = g.get("home_last5_net_rtg", 0); an = g.get("away_last5_net_rtg", 0)
    h_out, a_out = g.get("home_players_out", 0), g.get("away_players_out", 0)
    spread = g.get("spread_away")

    if isinstance(hw, (int, float)) and isinstance(aw, (int, float)):
        if hw >= 4 and aw <= 1:
            parts.append(f"🔥 {home} rolling ({int(hw)}-{5-int(hw)} L5) vs a struggling {away}")
        elif aw >= 4 and hw <= 1:
            parts.append(f"🔥 {away} in form ({int(aw)}-{5-int(aw)} L5) coming into this road game")
        elif hw >= 4:
            parts.append(f"📈 {home} hot at home — {int(hw)}-{5-int(hw)} last 5")

    if h_out >= 2 and a_out == 0:
        parts.append(f"⚠️ {home} missing {h_out} players — depth tested tonight")
    elif a_out >= 2 and h_out == 0:
        parts.append(f"⚠️ {away} shorthanded ({a_out} out) on the road")

    if isinstance(spread, (int, float)) and not pd.isna(spread):
        if isinstance(hn, (int, float)) and isinstance(an, (int, float)):
            if spread < -3 and an > hn + 3:
                parts.append(f"📊 {away} favored but {home} has stronger recent form")
            elif spread > 3 and hn > an + 3:
                parts.append(f"📊 {home} favored and backed by superior recent form")

    edge = g.get("ml_edge")
    if edge and edge["label"] == "Strong":
        d = g.get("home_team") if edge["direction"] == "home" else g.get("away_team")
        parts.append(f"💡 Model flags {edge['magnitude']}% edge on {d}")

    return " · ".join(parts[:2]) if parts else None


# ---------------------------------------------------------------------------
# Plotly chart builders
# ---------------------------------------------------------------------------
def _prob_bar_chart(away_abbr, home_abbr, away_pct, home_pct):
    """Horizontal stacked bar showing win probability split."""
    fig = go.Figure()
    fig.add_trace(go.Bar(
        name=away_abbr, x=[away_pct], y=[""], orientation="h",
        marker_color="#388bfd",
        text=f"<b>{away_abbr}  {away_pct}%</b>",
        textposition="inside", insidetextanchor="middle",
        textfont=dict(size=13, color="white"),
        hovertemplate=f"{away_abbr}: {away_pct}% win probability<extra></extra>",
    ))
    fig.add_trace(go.Bar(
        name=home_abbr, x=[home_pct], y=[""], orientation="h",
        marker_color="#f85149",
        text=f"<b>{home_abbr}  {home_pct}%</b>",
        textposition="inside", insidetextanchor="middle",
        textfont=dict(size=13, color="white"),
        hovertemplate=f"{home_abbr}: {home_pct}% win probability<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="#161b22",
        plot_bgcolor="#0d1117",
        font=dict(color="#c9d1d9", family="Inter, system-ui, sans-serif", size=12),
        barmode="stack",
        height=52,
        showlegend=False,
        margin=dict(l=0, r=0, t=0, b=0),
        xaxis=dict(visible=False, range=[0, 100]),
        yaxis=dict(visible=False),
        bargap=0,
    )
    fig.update_traces(marker_line_width=0)
    return fig


def _form_chart(games):
    """Horizontal bar chart — net rating for all teams in today's slate."""
    rows = []
    seen = set()
    for g in games:
        for side in ("home", "away"):
            abbr = g.get(f"{side}_abbr", "")
            net  = g.get(f"{side}_last5_net_rtg")
            if abbr and abbr not in seen and isinstance(net, (int, float)):
                rows.append({"Team": abbr, "Net Rtg": net})
                seen.add(abbr)

    if not rows:
        return None

    df = pd.DataFrame(rows).sort_values("Net Rtg")
    colors = ["#f85149" if v < 0 else "#3fb950" for v in df["Net Rtg"]]

    fig = go.Figure(go.Bar(
        x=df["Net Rtg"], y=df["Team"], orientation="h",
        marker_color=colors,
        text=[f"{v:+.1f}" for v in df["Net Rtg"]],
        textposition="outside",
        textfont=dict(size=11, color="#c9d1d9"),
        hovertemplate="%{y}: %{x:+.1f} net rating (L5)<extra></extra>",
    ))
    fig.update_layout(
        **_PLOTLY_BASE,
        height=max(280, len(rows) * 28),
        title=dict(text="Last-5 Net Rating", font=dict(size=13, color="#8b949e"), x=0),
        xaxis=dict(title="", **_AXIS),
        yaxis=dict(title="", **_AXIS),
        margin=dict(l=0, r=40, t=36, b=0),
    )
    return fig


def _market_vs_model_chart(games):
    """Grouped bar — market implied % vs model % for each matchup."""
    rows = []
    for g in games:
        home = g.get("home_abbr", "")
        away = g.get("away_abbr", "")
        ml_h = g.get("moneyline_home")
        implied = implied_probability_from_moneyline(ml_h) * 100 if isinstance(ml_h, (int, float)) else 50
        model   = g.get("ml_home_pct", 50)
        rows.append({
            "Matchup": f"{away}@{home}",
            "Market": round(implied, 1),
            "Model": round(model, 1),
        })

    if not rows:
        return None

    df = pd.DataFrame(rows)
    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Market Implied",
        x=df["Matchup"], y=df["Market"],
        marker_color="#388bfd",
        text=df["Market"].apply(lambda v: f"{v:.1f}%"),
        textposition="outside", textfont=dict(size=10, color="#c9d1d9"),
        hovertemplate="%{x}<br>Market: %{y:.1f}%<extra></extra>",
    ))
    fig.add_trace(go.Bar(
        name="ML Model",
        x=df["Matchup"], y=df["Model"],
        marker_color="#bc8cff",
        text=df["Model"].apply(lambda v: f"{v:.1f}%"),
        textposition="outside", textfont=dict(size=10, color="#c9d1d9"),
        hovertemplate="%{x}<br>Model: %{y:.1f}%<extra></extra>",
    ))
    fig.update_layout(
        **_PLOTLY_BASE,
        barmode="group",
        height=320,
        title=dict(text="Home Win % — Market vs Model", font=dict(size=13, color="#8b949e"), x=0),
        yaxis=dict(title="Win %", range=[0, 100], ticksuffix="%", **_AXIS),
        xaxis=dict(title="", **_AXIS),
        legend=dict(orientation="h", y=1.1, x=1, xanchor="right",
                    font=dict(size=11, color="#8b949e"), bgcolor="rgba(0,0,0,0)"),
        bargap=0.25,
        margin=dict(l=0, r=0, t=48, b=0),
    )
    return fig


def _spread_scatter(games):
    """Scatter — Vegas spread vs model home win probability."""
    rows = []
    for g in games:
        spread = g.get("spread_away")
        model  = g.get("ml_home_pct", 50)
        if isinstance(spread, (int, float)) and not pd.isna(spread):
            rows.append({
                "Matchup": f"{g.get('away_abbr','')}@{g.get('home_abbr','')}",
                "Spread (Away)": spread,
                "Model Home %": model,
            })
    if not rows:
        return None

    df = pd.DataFrame(rows)
    fig = px.scatter(
        df, x="Spread (Away)", y="Model Home %",
        text="Matchup",
        color="Model Home %",
        color_continuous_scale=[[0, "#388bfd"], [0.5, "#8b949e"], [1, "#f85149"]],
        range_color=[30, 70],
    )
    fig.update_traces(
        textposition="top center",
        textfont=dict(size=10, color="#c9d1d9"),
        marker=dict(size=12),
    )
    fig.update_layout(
        **_PLOTLY_BASE,
        height=320,
        title=dict(text="Spread vs Model Home Win Probability", font=dict(size=13, color="#8b949e"), x=0),
        yaxis=dict(title="Model Home Win %", ticksuffix="%", range=[30, 75], **_AXIS),
        xaxis=dict(title="Away Spread", **_AXIS),
        coloraxis_showscale=False,
        margin=dict(l=0, r=0, t=40, b=0),
    )
    return fig


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300)
def load_local_data() -> dict | None:
    est = pytz.timezone("US/Eastern")
    today = datetime.now(est).strftime("%Y-%m-%d")
    games_path = os.path.join(RAW_DIR, f"games_{today}.csv")
    if not os.path.exists(games_path):
        return None
    try:
        data = {"games": pd.read_csv(games_path)}
        for key, fname in [
            ("odds",     f"odds_{today}.csv"),
            ("injuries", f"injuries_{today}.csv"),
            ("form",     f"form_{today}.csv"),
        ]:
            path = os.path.join(RAW_DIR, fname)
            data[key] = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
        return data if not data["games"].empty else None
    except Exception:
        return None


@st.cache_data(ttl=600)
def load_athena_data() -> pd.DataFrame | None:
    try:
        import boto3
        client   = boto3.client("athena", region_name=AWS_REGION)
        s3_client = boto3.client("s3",    region_name=AWS_REGION)
        est = pytz.timezone("US/Eastern")
        today_str = datetime.now(est).strftime("%Y-%m-%d")
        query = (
            f"SELECT * FROM {GLUE_DATABASE}.marts_daily_slate "
            f"WHERE game_date = DATE '{today_str}'"
        )
        resp = client.start_query_execution(
            QueryString=query,
            QueryExecutionContext={"Database": GLUE_DATABASE},
            ResultConfiguration={"OutputLocation": f"s3://{S3_ATHENA_RESULTS}/streamlit/"},
        )
        qid = resp["QueryExecutionId"]
        for _ in range(30):
            state = client.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]["State"]
            if state == "SUCCEEDED":
                obj = s3_client.get_object(Bucket=S3_ATHENA_RESULTS, Key=f"streamlit/{qid}.csv")
                df  = pd.read_csv(io.BytesIO(obj["Body"].read()))
                return df if not df.empty else None
            if state in ("FAILED", "CANCELLED"):
                return None
            time.sleep(1)
    except Exception:
        return None
    return None


def load_data() -> tuple:
    if DATA_MODE == "demo":
        return generate_demo_slate(n_games=7), "demo"
    if DATA_MODE == "live":
        df = load_athena_data()
        return (df, "athena") if df is not None else (generate_demo_slate(n_games=7), "demo")
    if DATA_MODE == "local":
        local = load_local_data()
        return (local, "local") if local is not None else (generate_demo_slate(n_games=7), "demo")
    # auto
    local = load_local_data()
    if local is not None:
        return local, "local"
    df = load_athena_data()
    if df is not None:
        return df, "athena"
    return generate_demo_slate(n_games=7), "demo"


def enrich_with_predictions(data, source: str) -> list:
    if source in ("local", "demo"):
        games_df    = data["games"]
        odds_df     = data.get("odds",     pd.DataFrame())
        injuries_df = data.get("injuries", pd.DataFrame())
        form_df     = data.get("form",     pd.DataFrame())

        home_col    = "HOME_TEAM"        if "HOME_TEAM"        in games_df.columns else "home_abbr"
        away_col    = "AWAY_TEAM"        if "AWAY_TEAM"        in games_df.columns else "away_abbr"
        home_id_col = "HOME_TEAM_ID"     if "HOME_TEAM_ID"     in games_df.columns else "home_team_id"
        away_id_col = "VISITOR_TEAM_ID"  if "VISITOR_TEAM_ID"  in games_df.columns else "away_team_id"
        status_col  = "GAME_STATUS_TEXT" if "GAME_STATUS_TEXT" in games_df.columns else "game_status"

        enriched = []
        for _, g in games_df.iterrows():
            row = dict(g)
            ha = str(g.get(home_col, "")).strip()
            aa = str(g.get(away_col, "")).strip()
            row.update({
                "home_abbr":    ha,
                "away_abbr":    aa,
                "home_team":    TEAM_ABBR_TO_NAME.get(ha, ha),
                "away_team":    TEAM_ABBR_TO_NAME.get(aa, aa),
                "home_team_id": g.get(home_id_col, TEAM_ABBR_TO_ID.get(ha, 0)),
                "away_team_id": g.get(away_id_col, TEAM_ABBR_TO_ID.get(aa, 0)),
                "game_status":  g.get(status_col, "TBD"),
            })

            # Odds
            if not odds_df.empty:
                hc = "home_team" if "home_team" in odds_df.columns else "HOME_TEAM"
                ac = "away_team" if "away_team" in odds_df.columns else "AWAY_TEAM"
                mask = (
                    odds_df[hc].astype(str).str.strip().isin([ha, TEAM_ABBR_TO_NAME.get(ha, "")]) &
                    odds_df[ac].astype(str).str.strip().isin([aa, TEAM_ABBR_TO_NAME.get(aa, "")])
                )
                if mask.any():
                    o = odds_df[mask].iloc[0]
                    row.update({
                        "moneyline_home": o.get("ml_home",     o.get("moneyline_home")),
                        "moneyline_away": o.get("ml_away",     o.get("moneyline_away")),
                        "spread_home":    o.get("spread_home"),
                        "spread_away":    o.get("spread_away"),
                        "total_over":     o.get("total_over"),
                        "bookmaker":      o.get("bookmaker", "DraftKings"),
                    })

            # Form
            if not form_df.empty:
                fid = "team_id" if "team_id" in form_df.columns else "TEAM_ID"
                for side, tid in [("home", int(row["home_team_id"])), ("away", int(row["away_team_id"]))]:
                    frm = form_df[form_df[fid].astype(int) == tid] if tid else pd.DataFrame()
                    if not frm.empty:
                        f = frm.iloc[0]
                        row[f"{side}_last5_w"]           = int(f.get("last_5_w", 0))
                        row[f"{side}_last5_l"]           = int(f.get("last_5_l", 0))
                        row[f"{side}_last5_pts_for"]     = f.get("last_5_pts_for", 0)
                        row[f"{side}_last5_pts_against"] = f.get("last_5_pts_against", 0)
                        row[f"{side}_last5_net_rtg"]     = f.get("last_5_net_rtg", 0)

            # Injuries — both ESPN CSV and demo data use "team_abbr" column
            for side, abbr in [("home", ha), ("away", aa)]:
                if not injuries_df.empty and "team_abbr" in injuries_df.columns:
                    team_inj = injuries_df[injuries_df["team_abbr"] == abbr]
                elif not injuries_df.empty and "Team" in injuries_df.columns:
                    # Legacy fallback: CBS-style full-name column
                    team_inj = injuries_df[injuries_df["Team"].astype(str).str.contains(
                        TEAM_ABBR_TO_NAME.get(abbr, abbr).split()[0], case=False, na=False
                    )]
                else:
                    team_inj = pd.DataFrame()

                if not team_inj.empty:
                    status_col_inj = (
                        "Status"        if "Status"        in team_inj.columns else
                        "injury_status" if "injury_status" in team_inj.columns else None
                    )
                    if status_col_inj:
                        s = team_inj[status_col_inj].astype(str).str.lower()
                        row[f"{side}_players_out"]          = int(s.str.contains("out", na=False).sum())
                        row[f"{side}_players_questionable"] = int(s.str.contains("questionable|doubtful", na=False).sum())
                    else:
                        row[f"{side}_players_out"] = row[f"{side}_players_questionable"] = 0
                    row[f"{side}_injuries"] = team_inj.rename(columns={
                        "Player": "player_name", "Position": "position", "Status": "injury_status"
                    }).to_dict("records")
                else:
                    row[f"{side}_players_out"] = row[f"{side}_players_questionable"] = 0
                    row[f"{side}_injuries"] = []

            enriched.append(row)
    else:
        # Athena — already-joined mart table
        enriched = []
        for _, row in data.iterrows():
            r = dict(row)
            r["home_abbr"]    = r.get("home_team_abbr", "")
            r["away_abbr"]    = r.get("away_team_abbr", "")
            r["home_team"]    = TEAM_ABBR_TO_NAME.get(r["home_abbr"], r["home_abbr"])
            r["away_team"]    = TEAM_ABBR_TO_NAME.get(r["away_abbr"], r["away_abbr"])
            r["home_team_id"] = TEAM_ABBR_TO_ID.get(r["home_abbr"], 0)
            r["away_team_id"] = TEAM_ABBR_TO_ID.get(r["away_abbr"], 0)
            r.setdefault("home_injuries", [])
            r.setdefault("away_injuries", [])
            enriched.append(r)

    # ML predictions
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
        row["ml_home_pct"]   = pred["home_win_pct"]
        row["ml_away_pct"]   = pred["away_win_pct"]
        row["ml_confidence"] = pred["confidence"]
        row["ml_signals"]    = pred["signals"]
        row["ml_edge"]       = pred["edge"]

    return enriched


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
def render_header(games: list, source: str):
    est  = pytz.timezone("US/Eastern")
    now  = datetime.now(est)
    n    = len(games)
    word = "Game" if n == 1 else "Games"

    pill_map = {
        "athena": ("🟢 Live Data",     "pill-live"),
        "local":  ("🟡 Pipeline Data", "pill-local"),
        "demo":   ("🔵 Demo Mode",     "pill-demo"),
    }
    label, css = pill_map.get(source, ("🔵 Demo Mode", "pill-demo"))

    st.markdown(
        f"""<div class="top-bar">
          <div class="top-title">🏀 NBA Intelligence</div>
          <div>
            <div class="top-date">{now.strftime("%A, %B %d, %Y")}</div>
            <div class="top-sub">{n} {word} on the Slate</div>
          </div>
          <span class="pill {css}">{label}</span>
        </div>""",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Per-card tab content
# ---------------------------------------------------------------------------
def _tab_overview(g):
    h_out = g.get("home_players_out", 0)
    a_out = g.get("away_players_out", 0)
    h_q   = g.get("home_players_questionable", 0)
    a_q   = g.get("away_players_questionable", 0)
    total = h_out + a_out + h_q + a_q

    # Badges row
    badge_html = ""
    if total == 0:
        badge_html += "<span class='badge b-green'>✓ All Clear</span>&nbsp;"
    elif h_out + a_out > 2:
        badge_html += f"<span class='badge b-red'>⚠ {h_out+a_out} Out · {h_q+a_q} GTD</span>&nbsp;"
    else:
        badge_html += f"<span class='badge b-yellow'>⚠ {h_out+a_out} Out · {h_q+a_q} GTD</span>&nbsp;"

    edge = g.get("ml_edge")
    if edge:
        t = g.get("home_abbr") if edge["direction"] == "home" else g.get("away_abbr")
        badge_html += f"<span class='badge b-purple'>⚡ {edge['label']} Edge: {t} +{edge['magnitude']}%</span>"

    st.markdown(badge_html, unsafe_allow_html=True)

    # Form stats
    st.markdown("<div class='sec'>Form · Last 5 Games</div>", unsafe_allow_html=True)
    home, away = g.get("home_abbr", ""), g.get("away_abbr", "")
    c1, c2, c3, c4 = st.columns(4)
    cells = [
        (c1, home, "L5",  f"{g.get('home_last5_w','-')}-{g.get('home_last5_l','-')}"),
        (c2, home, "Net", _fmt_net(g.get("home_last5_net_rtg"))),
        (c3, away, "L5",  f"{g.get('away_last5_w','-')}-{g.get('away_last5_l','-')}"),
        (c4, away, "Net", _fmt_net(g.get("away_last5_net_rtg"))),
    ]
    for col, abbr, lbl, val in cells:
        with col:
            st.markdown(
                f"<div class='sp'><div class='sp-label'>{abbr} {lbl}</div>"
                f"<div class='sp-val'>{val}</div></div>",
                unsafe_allow_html=True,
            )

    # Insight
    insight = _generate_insight(g)
    if insight:
        st.markdown(f"<div class='insight'>{insight}</div>", unsafe_allow_html=True)


def _tab_betting(g):
    home, away = g.get("home_abbr", ""), g.get("away_abbr", "")

    # Lines
    st.markdown("<div class='sec'>Lines</div>", unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    lines = [
        (c1, "Spread",      _fmt_spread(g.get("spread_away"))),
        (c2, "O/U",         _fmt_total(g.get("total_over"))),
        (c3, f"{away} ML",  _fmt_ml(g.get("moneyline_away"))),
        (c4, f"{home} ML",  _fmt_ml(g.get("moneyline_home"))),
    ]
    for col, lbl, val in lines:
        with col:
            st.markdown(
                f"<div class='sp'><div class='sp-label'>{lbl}</div>"
                f"<div class='sp-val'>{val}</div></div>",
                unsafe_allow_html=True,
            )

    # Model vs Market
    st.markdown("<div class='sec'>Model vs Market · Home Win %</div>", unsafe_allow_html=True)
    ml_h    = g.get("moneyline_home")
    implied = implied_probability_from_moneyline(ml_h) * 100 if isinstance(ml_h, (int, float)) else 50
    model   = g.get("ml_home_pct", 50)
    diff    = model - implied
    diff_color = "#3fb950" if diff > 0 else "#f85149"

    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown(f"<div class='sp'><div class='sp-label'>Market {home}%</div><div class='sp-val'>{implied:.1f}%</div></div>", unsafe_allow_html=True)
    with m2:
        st.markdown(f"<div class='sp'><div class='sp-label'>Model {home}%</div><div class='sp-val'>{model:.1f}%</div></div>", unsafe_allow_html=True)
    with m3:
        st.markdown(f"<div class='sp'><div class='sp-label'>Edge</div><div class='sp-val' style='color:{diff_color}'>{diff:+.1f}%</div></div>", unsafe_allow_html=True)

    # Edge callout
    edge = g.get("ml_edge")
    if edge:
        d   = g.get("home_team") if edge["direction"] == "home" else g.get("away_team")
        conf = g.get("ml_confidence", 0)
        st.markdown(
            f"<div class='edge-strip'><strong>{edge['label']} Edge</strong> on {d} — "
            f"+{edge['magnitude']}% vs market &nbsp;·&nbsp; confidence {conf:.0%}</div>",
            unsafe_allow_html=True,
        )


def _tab_injuries(g):
    home, away = g.get("home_abbr", ""), g.get("away_abbr", "")
    h_out = g.get("home_players_out", 0); a_out = g.get("away_players_out", 0)
    h_q   = g.get("home_players_questionable", 0); a_q = g.get("away_players_questionable", 0)

    if h_out + a_out + h_q + a_q == 0:
        st.markdown("<span class='badge b-green'>✓ All Clear — No significant injuries reported</span>", unsafe_allow_html=True)
        return

    col1, col2 = st.columns(2)
    for col, side, abbr in [(col1, "away", away), (col2, "home", home)]:
        with col:
            st.markdown(f"<div class='sec'>{TEAM_ABBR_TO_NAME.get(abbr, abbr)}</div>", unsafe_allow_html=True)
            injuries = g.get(f"{side}_injuries", [])
            if injuries:
                for inj in injuries:
                    status = inj.get("injury_status", "Unknown")
                    bc     = "b-red" if "out" in status.lower() else "b-yellow"
                    name   = inj.get("player_name", "Unknown")
                    pos    = inj.get("position", "")
                    pos_str = f" ({pos})" if pos else ""
                    st.markdown(
                        f"<span class='badge {bc}'>{status}</span> **{name}**{pos_str}",
                        unsafe_allow_html=True,
                    )
            else:
                out_n = g.get(f"{side}_players_out", 0)
                q_n   = g.get(f"{side}_players_questionable", 0)
                if out_n or q_n:
                    st.caption(f"{out_n} out · {q_n} questionable")
                else:
                    st.caption("No injuries reported")


def _tab_form(g):
    home, away = g.get("home_abbr", ""), g.get("away_abbr", "")

    for side, abbr in [("away", away), ("home", home)]:
        label = f"{TEAM_ABBR_TO_NAME.get(abbr, abbr)} {'(Home)' if side == 'home' else '(Away)'}"
        st.markdown(f"<div class='sec'>{label}</div>", unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        w   = g.get(f"{side}_last5_w", "—")
        l   = g.get(f"{side}_last5_l", "—")
        ppg = g.get(f"{side}_last5_pts_for")
        opp = g.get(f"{side}_last5_pts_against")
        net = g.get(f"{side}_last5_net_rtg")
        net_color = ("#3fb950" if isinstance(net, (int, float)) and net > 0 else "#f85149")

        with c1:
            st.markdown(f"<div class='sp'><div class='sp-label'>W-L</div><div class='sp-val'>{w}-{l}</div></div>", unsafe_allow_html=True)
        with c2:
            st.markdown(f"<div class='sp'><div class='sp-label'>PPG</div><div class='sp-val'>{f'{ppg:.1f}' if isinstance(ppg,(int,float)) else '—'}</div></div>", unsafe_allow_html=True)
        with c3:
            st.markdown(f"<div class='sp'><div class='sp-label'>Opp PPG</div><div class='sp-val'>{f'{opp:.1f}' if isinstance(opp,(int,float)) else '—'}</div></div>", unsafe_allow_html=True)
        with c4:
            st.markdown(f"<div class='sp'><div class='sp-label'>Net Rtg</div><div class='sp-val' style='color:{net_color}'>{_fmt_net(net)}</div></div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Game card
# ---------------------------------------------------------------------------
def render_game_card(g):
    home_abbr = g.get("home_abbr", "")
    away_abbr = g.get("away_abbr", "")
    home_id   = g.get("home_team_id", 0)
    away_id   = g.get("away_team_id", 0)
    tip       = g.get("game_status", "TBD")
    away_pct  = g.get("ml_away_pct", 50)
    home_pct  = g.get("ml_home_pct", 50)

    with st.container(border=True):
        # ── Matchup header ──────────────────────
        left, mid, right = st.columns([5, 2, 5])

        with left:
            la, lb = st.columns([1, 3])
            with la:
                _logo(away_id, 44)
            with lb:
                st.markdown(
                    f"<div class='team-abbr'>{away_abbr}</div>"
                    f"<div class='team-city'>{g.get('away_team', away_abbr)}</div>",
                    unsafe_allow_html=True,
                )

        with mid:
            st.markdown(
                f"<div class='vs-col' style='padding-top:8px;'>"
                f"<div class='at-sign'>@</div>"
                f"<div class='tip-time'>{tip}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

        with right:
            ra, rb = st.columns([1, 3])
            with ra:
                _logo(home_id, 44)
            with rb:
                st.markdown(
                    f"<div class='team-abbr'>{home_abbr}</div>"
                    f"<div class='team-city'>{g.get('home_team', home_abbr)}</div>"
                    f"<div class='home-tag'>Home</div>",
                    unsafe_allow_html=True,
                )

        # ── Win probability bar (Plotly) ────────
        st.plotly_chart(
            _prob_bar_chart(away_abbr, home_abbr, away_pct, home_pct),
            use_container_width=True,
            config={"displayModeBar": False},
        )

        # ── Detail tabs ─────────────────────────
        t1, t2, t3, t4 = st.tabs(["Overview", "Betting", "Injuries", "Form"])
        with t1: _tab_overview(g)
        with t2: _tab_betting(g)
        with t3: _tab_injuries(g)
        with t4: _tab_form(g)


# ---------------------------------------------------------------------------
# Analytics section — full-width charts below the cards
# ---------------------------------------------------------------------------
def render_analytics(games: list):
    st.markdown("---")
    st.markdown("### 📊 Slate Analytics")

    col_a, col_b = st.columns(2)

    with col_a:
        fig = _market_vs_model_chart(games)
        if fig:
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    with col_b:
        fig = _spread_scatter(games)
        if fig:
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    fig = _form_chart(games)
    if fig:
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


# ---------------------------------------------------------------------------
# Model details section
# ---------------------------------------------------------------------------
def render_model_section(games: list):
    with st.expander("🤖 Model Details & Signal Breakdown", expanded=False):
        st.markdown("""
**Three-layer signal blend**

| Layer | Weight | Source |
|---|---|---|
| Spread → probability | 65% | Logistic function calibrated on NBA historical data |
| Moneyline implied prob | 35% | Vig-removed DraftKings odds |
| Form + injury adjustments | ±10% additive | Last-5 net rating delta · players out |

The model flags an **edge** when its adjusted probability diverges from the raw market implied probability by more than 3%.
        """)
        st.markdown("---")
        for g in games:
            matchup = f"{g.get('away_abbr','')} @ {g.get('home_abbr','')}"
            signals = g.get("ml_signals", {})
            conf    = g.get("ml_confidence", 0)
            lbl     = "High" if conf > 0.3 else "Medium" if conf > 0.15 else "Low"
            with st.expander(f"{matchup}  ·  model: **{g.get('ml_home_pct',50)}%** home  ·  confidence: {lbl}"):
                s1, s2, s3 = st.columns(3)
                with s1:
                    st.metric("Spread signal",  f"{signals.get('spread', 0.5):.1%}")
                with s2:
                    st.metric("ML signal",      f"{signals.get('moneyline', 0.5):.1%}")
                with s3:
                    adj = signals.get("form_adjustment", 0)
                    st.metric("Form adj", f"{adj:+.1%}", delta=f"{adj:+.1%}",
                              delta_color="normal" if adj >= 0 else "inverse")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    data, source = load_data()
    games = enrich_with_predictions(data, source)

    if not games:
        st.warning("No games scheduled today. Check back tomorrow!")
        return

    render_header(games, source)

    # 2-column game grid
    for i in range(0, len(games), 2):
        pair = games[i : i + 2]
        cols = st.columns(2)
        for col, g in zip(cols, pair):
            with col:
                render_game_card(g)

    render_analytics(games)
    render_model_section(games)


if __name__ == "__main__":
    main()
