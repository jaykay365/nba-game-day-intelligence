"""
NBA Game Day Intelligence dashboard.

Streamlit app: today's games, betting lines, injuries, recent form, and
a logistic-regression win probability model on top of the spread.
"""
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import io
import os
import re
import time
import pytz
from datetime import datetime

from config import (
    AWS_REGION, S3_ATHENA_RESULTS, GLUE_DATABASE,
    TEAM_ABBR_TO_ID, TEAM_ABBR_TO_NAME,
    RAW_DIR, DATA_DIR, DATA_MODE,
)
from models.win_probability import (
    predict_game, implied_probability_from_moneyline,
    expected_value, kelly_fraction,
)
from data_demo import generate_demo_slate

# Page config (theme lives in .streamlit/config.toml)
st.set_page_config(
    page_title="NBA Game Day Intelligence",
    page_icon="🏀",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# CSS for the bits config.toml can't reach (cards, badges, layout)
st.markdown("""
<style>
  /* Hide sidebar and its toggle arrow */
  section[data-testid="stSidebar"],
  [data-testid="collapsedControl"] { display: none !important; }

  /* Page layout */
  .block-container { padding-top: 1.2rem !important; max-width: 1400px; }

  /* Top header */
  .top-bar {
    display: flex; align-items: center; justify-content: space-between;
    flex-wrap: wrap; gap: 10px;
    padding: 16px 28px;
    background: linear-gradient(135deg, #161b22 0%, #1a2030 100%);
    border: 1px solid #21262d;
    border-radius: 16px;
    margin-bottom: 24px;
  }
  .top-title { font-size: 1.15rem; font-weight: 800; color: #f0f6fc; letter-spacing: -0.3px; }
  .top-date  { font-size: 1.05rem; font-weight: 700; color: #f0f6fc; text-align: center; }
  .top-sub   { font-size: 0.7rem; color: #8b949e; text-align: center; margin-top: 4px; }

  /* Source pill */
  .pill { display: inline-block; padding: 5px 14px; border-radius: 20px;
          font-size: 0.68rem; font-weight: 700; letter-spacing: .5px; text-transform: uppercase; white-space: nowrap; }
  .pill-live  { background: rgba(63,185,80,.15);  color: #3fb950; border: 1px solid rgba(63,185,80,.35); }
  .pill-local { background: rgba(210,153,34,.15); color: #d29922; border: 1px solid rgba(210,153,34,.35); }
  .pill-demo  { background: rgba(88,166,255,.15); color: #58a6ff; border: 1px solid rgba(88,166,255,.35); }

  /* Matchup header row (pure HTML, no nested Streamlit columns) */
  .matchup-row {
    display: flex; align-items: center; justify-content: space-between;
    gap: 8px; padding: 4px 0 12px 0;
  }
  .team-side {
    display: flex; align-items: center; gap: 12px;
    flex: 1; min-width: 0;
  }
  .team-side.home { flex-direction: row-reverse; text-align: right; }
  .team-logo { width: 48px; height: 48px; object-fit: contain; flex-shrink: 0; }
  .team-info { min-width: 0; }
  .team-abbr {
    font-size: 1.55rem; font-weight: 900; color: #f0f6fc;
    line-height: 1; white-space: nowrap;
  }
  .team-city {
    font-size: 0.67rem; color: #8b949e; margin-top: 3px;
    line-height: 1.25; max-width: 150px;
  }
  .home-tag {
    font-size: 0.56rem; font-weight: 700; color: #58a6ff;
    text-transform: uppercase; letter-spacing: .6px; margin-top: 3px;
  }
  .vs-center { text-align: center; flex-shrink: 0; min-width: 86px; }
  .at-sign   { font-size: 0.7rem; font-weight: 700; color: #484f58;
               text-transform: uppercase; letter-spacing: 1px; }
  .tip-time  { font-size: 0.8rem; font-weight: 600; color: #8b949e; margin-top: 5px;
               white-space: nowrap; }
  .final-score { font-size: 1.15rem; font-weight: 800; color: #f0f6fc; margin-top: 4px;
                 white-space: nowrap; letter-spacing: 0.5px; }
  .chart-note { font-size: 0.7rem; color: #8b949e; margin: -6px 0 14px 2px; line-height: 1.45; }

  /* Stat pill */
  .sp {
    background: #0d1117; border: 1px solid #21262d; border-radius: 10px;
    padding: 9px 8px; text-align: center; min-width: 0;
  }
  .sp-label {
    font-size: 0.58rem; color: #484f58; text-transform: uppercase;
    letter-spacing: .4px; word-break: break-word; line-height: 1.3;
  }
  .sp-val { font-size: 0.97rem; font-weight: 800; color: #f0f6fc; margin-top: 3px; white-space: nowrap; }

  /* Badges */
  .badge { display: inline-block; padding: 3px 10px; border-radius: 20px;
           font-size: 0.62rem; font-weight: 700; text-transform: uppercase;
           letter-spacing: .5px; white-space: nowrap; }
  .b-green  { background: rgba(63,185,80,.15);   color: #3fb950; border: 1px solid rgba(63,185,80,.3); }
  .b-red    { background: rgba(248,81,73,.15);   color: #f85149; border: 1px solid rgba(248,81,73,.3); }
  .b-yellow { background: rgba(210,153,34,.15);  color: #d29922; border: 1px solid rgba(210,153,34,.3); }
  .b-purple { background: rgba(188,140,255,.15); color: #bc8cff; border: 1px solid rgba(188,140,255,.3); }
  .b-blue   { background: rgba(88,166,255,.15);  color: #58a6ff; border: 1px solid rgba(88,166,255,.3); }

  /* Insight / edge strips */
  .insight {
    background: rgba(88,166,255,.06); border-left: 3px solid #58a6ff;
    padding: 8px 13px; border-radius: 0 8px 8px 0;
    font-size: 0.77rem; color: #c9d1d9; margin-top: 10px; line-height: 1.5;
  }
  .edge-strip {
    background: rgba(63,185,80,.07); border-left: 3px solid #3fb950;
    padding: 8px 13px; border-radius: 0 8px 8px 0;
    font-size: 0.77rem; color: #c9d1d9; margin-top: 6px; line-height: 1.5;
  }

  /* Section micro-label */
  .sec {
    font-size: 0.6rem; font-weight: 700; color: #484f58;
    text-transform: uppercase; letter-spacing: .9px; margin: 12px 0 7px 0;
  }

  /* Tabs */
  .stTabs [data-baseweb="tab-list"] {
    gap: 3px; background: #0d1117; border-radius: 10px;
    padding: 3px; border: 1px solid #21262d;
  }
  .stTabs [data-baseweb="tab"] {
    border-radius: 7px; color: #8b949e;
    font-size: 0.76rem; font-weight: 600; padding: 5px 14px;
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

  /* Finals / playoff banner */
  .finals-banner {
    background: linear-gradient(135deg, #1a1a2e 0%, #0d1b3e 100%);
    border: 1px solid #d4a017; border-radius: 14px;
    padding: 14px 22px; margin-bottom: 20px;
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
  }
  .finals-title { font-size: 1.0rem; font-weight: 900; color: #ffd700; letter-spacing: 0.5px; }
  .finals-sub   { font-size: 0.72rem; color: #c9d1d9; margin-top: 3px; }
  .series-pill  {
    background: rgba(212,160,23,.18); border: 1px solid rgba(212,160,23,.4);
    color: #ffd700; font-size: 0.7rem; font-weight: 700;
    padding: 5px 14px; border-radius: 20px; white-space: nowrap;
    text-transform: uppercase; letter-spacing: .5px;
  }

  /* Slate summary row */
  .slate-summary {
    display: flex; gap: 12px; margin-bottom: 20px;
  }
  .ss-card {
    flex: 1; background: #0d1117; border: 1px solid #21262d;
    border-radius: 12px; padding: 12px 16px; text-align: center;
  }
  .ss-val   { font-size: 1.3rem; font-weight: 800; color: #f0f6fc; }
  .ss-label { font-size: 0.62rem; color: #484f58; text-transform: uppercase;
              letter-spacing: .7px; margin-top: 3px; }

  /* Game-card playoff tag */
  .playoff-tag {
    display: inline-block; padding: 2px 10px; border-radius: 20px;
    font-size: 0.58rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: .6px; background: rgba(212,160,23,.15);
    color: #ffd700; border: 1px solid rgba(212,160,23,.35); margin-bottom: 8px;
  }

  /* Hide Streamlit chrome */
  #MainMenu, footer, .stDeployButton { visibility: hidden; }
</style>
""", unsafe_allow_html=True)


# Plotly dark template. Each chart adds its own axis config.
_PLOTLY_BASE = dict(
    paper_bgcolor="#161b22",
    plot_bgcolor="#0d1117",
    font=dict(color="#c9d1d9", family="Inter, system-ui, sans-serif", size=12),
)
_AXIS = dict(gridcolor="#21262d", zerolinecolor="#21262d", tickfont=dict(size=11))


# Helpers
def _num(v):
    """Coerce to float, treating None/NaN/strings-of-junk as missing.
    Numpy scalars from pandas fail isinstance(int/float) checks, so all
    numeric gating goes through here."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else f

def _fmt_spread(v):
    n = _num(v)
    return f"{n:+.1f}" if n is not None else "—"

def _fmt_ml(v):
    n = _num(v)
    return f"{int(n):+d}" if n is not None else "—"

def _fmt_total(v):
    n = _num(v)
    return f"{n:.1f}" if n is not None else "—"

def _fmt_net(v):
    n = _num(v)
    return f"{n:+.1f}" if n is not None else "—"


# ESPN's series summaries use their short team codes
_ESPN_SHORT_FIX = {"GS": "GSW", "NY": "NYK", "NO": "NOP", "SA": "SAS"}

def _normalize_series(summary: str) -> str:
    for short, full in _ESPN_SHORT_FIX.items():
        summary = re.sub(rf"\b{short}\b", full, summary)
    return summary


def _is_postseason(g) -> bool:
    try:
        if int(g.get("season_type") or 0) == 3:
            return True
    except (ValueError, TypeError):
        pass
    return bool(str(g.get("game_note") or "").strip())


def render_playoff_banner(games: list):
    """Banner with round + series status, driven by scraped ESPN metadata."""
    candidates = [g for g in games if _is_postseason(g) and str(g.get("game_note") or "").strip()]
    if not candidates:
        return
    # prefer the Finals if multiple playoff games are on the slate
    g = next((c for c in candidates if "finals" in str(c.get("game_note")).lower()), candidates[0])

    note   = str(g.get("game_note")).replace(" - ", " — ")
    series = _normalize_series(str(g.get("series_summary") or "")).strip()
    pill   = series if series else "Postseason"
    sub    = (f"{g.get('away_team','')} at {g.get('home_team','')}"
              f" &nbsp;·&nbsp; {g.get('game_status','')}")

    st.markdown(
        f"""<div class="finals-banner">
          <div>
            <div class="finals-title">🏆 {note}</div>
            <div class="finals-sub">{sub}</div>
          </div>
          <span class="series-pill">{pill}</span>
        </div>""",
        unsafe_allow_html=True,
    )


def render_slate_summary(games: list):
    """Single row of aggregate slate stats."""
    n = len(games)
    total_out = sum(g.get("home_players_out", 0) + g.get("away_players_out", 0) for g in games)
    edges = sum(1 for g in games if g.get("ml_edge"))
    avg_total = None
    totals = [g.get("total_over") for g in games if isinstance(g.get("total_over"), (int, float))]
    if totals:
        avg_total = sum(totals) / len(totals)

    cards = [
        (str(n), "Games Today"),
        (str(edges), "Model Edges"),
        (str(total_out), "Players Out"),
        (f"{avg_total:.1f}" if avg_total else "—", "Avg O/U"),
    ]
    parts = "".join(
        f"<div class='ss-card'><div class='ss-val'>{v}</div><div class='ss-label'>{l}</div></div>"
        for v, l in cards
    )
    st.markdown(f"<div class='slate-summary'>{parts}</div>", unsafe_allow_html=True)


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
            parts.append(f"📈 {home} hot at home: {int(hw)}-{5-int(hw)} last 5")

    if h_out >= 2 and a_out == 0:
        parts.append(f"⚠️ {home} missing {h_out} players, depth tested tonight")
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


# Plotly chart builders
def _prob_bar_chart(away_abbr, home_abbr, away_pct, home_pct):
    """Horizontal stacked bar showing win probability split.

    Labels are pinned annotations at the bar edges instead of in-bar text,
    so lopsided splits (e.g. 88/12) never hide the small side's label.
    """
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=[away_pct], y=[""], orientation="h", marker_color="#388bfd",
        hovertemplate=f"{away_abbr}: {away_pct}% win probability<extra></extra>",
    ))
    fig.add_trace(go.Bar(
        x=[home_pct], y=[""], orientation="h", marker_color="#f85149",
        hovertemplate=f"{home_abbr}: {home_pct}% win probability<extra></extra>",
    ))
    fig.add_annotation(x=1.5, y=0, text=f"<b>{away_abbr} {away_pct}%</b>",
                       showarrow=False, xanchor="left",
                       font=dict(size=13, color="white"))
    fig.add_annotation(x=98.5, y=0, text=f"<b>{home_abbr} {home_pct}%</b>",
                       showarrow=False, xanchor="right",
                       font=dict(size=13, color="white"))
    # 50/50 reference tick
    fig.add_shape(type="line", x0=50, x1=50, y0=-0.5, y1=0.5,
                  line=dict(color="rgba(240,246,252,.45)", width=1, dash="dot"))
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
    """Horizontal bar chart of net rating for every team in today's slate."""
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
        cliponaxis=False,
        hovertemplate="%{y}: %{x:+.1f} net rating (L5)<extra></extra>",
    ))
    fig.add_vline(x=0, line=dict(color="#484f58", width=1))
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
    """Grouped bar comparing market implied % to model % for each matchup."""
    rows = []
    for g in games:
        home = g.get("home_abbr", "")
        away = g.get("away_abbr", "")
        ml_h = _num(g.get("moneyline_home"))
        implied = implied_probability_from_moneyline(ml_h) * 100 if ml_h is not None else 50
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
    fig.update_traces(cliponaxis=False)
    fig.add_hline(y=50, line=dict(color="rgba(139,148,158,.4)", width=1, dash="dot"))
    fig.update_layout(
        **_PLOTLY_BASE,
        barmode="group",
        height=320,
        title=dict(text="Home Win %: Market vs Model", font=dict(size=13, color="#8b949e"), x=0),
        yaxis=dict(title="Win %", range=[0, 108], ticksuffix="%", **_AXIS),
        xaxis=dict(title="", **_AXIS),
        legend=dict(orientation="h", y=1.12, x=1, xanchor="right",
                    font=dict(size=11, color="#8b949e"), bgcolor="rgba(0,0,0,0)"),
        bargap=0.25,
        margin=dict(l=0, r=0, t=48, b=0),
    )
    return fig


def _edge_chart(games):
    """Diverging bars: how far the model leans away from the market, per game.

    Right (green) = model likes the home team more than the market does;
    left (red) = model likes the away team more.
    """
    rows = []
    for g in games:
        ml_h = _num(g.get("moneyline_home"))
        if ml_h is None:
            continue
        implied = implied_probability_from_moneyline(ml_h) * 100
        model   = g.get("ml_home_pct", 50)
        diff    = model - implied
        team    = g.get("home_abbr", "") if diff >= 0 else g.get("away_abbr", "")
        rows.append({
            "matchup": f"{g.get('away_abbr','')} @ {g.get('home_abbr','')}",
            "diff": round(diff, 1),
            "label": f"{team} +{abs(diff):.1f}",
        })
    if not rows:
        return None

    df = pd.DataFrame(rows).sort_values("diff")
    colors = ["#3fb950" if v >= 0 else "#f85149" for v in df["diff"]]

    fig = go.Figure(go.Bar(
        x=df["diff"], y=df["matchup"], orientation="h",
        marker_color=colors,
        text=df["label"], textposition="outside",
        textfont=dict(size=11, color="#c9d1d9"),
        cliponaxis=False,
        hovertemplate="%{y}<br>model vs market: %{x:+.1f} pp<extra></extra>",
    ))
    fig.add_vline(x=0, line=dict(color="#484f58", width=1))
    span = max(8.0, float(df["diff"].abs().max()) * 1.6)
    fig.update_layout(
        **_PLOTLY_BASE,
        height=320,
        title=dict(text="Where the Model Disagrees With the Market",
                   font=dict(size=13, color="#8b949e"), x=0),
        xaxis=dict(title="percentage points vs market", range=[-span, span], **_AXIS),
        yaxis=dict(title="", **_AXIS),
        margin=dict(l=0, r=10, t=40, b=0),
    )
    return fig


# Data loading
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
                # playoff metadata: scraped CSVs use uppercase, demo lowercase
                "season_type":    g.get("SEASON_TYPE",    g.get("season_type", "")),
                "game_note":      g.get("GAME_NOTE",      g.get("game_note", "")),
                "series_summary": g.get("SERIES_SUMMARY", g.get("series_summary", "")),
                "home_score":     g.get("HOME_SCORE",     g.get("home_score", "")),
                "away_score":     g.get("AWAY_SCORE",     g.get("away_score", "")),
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
                        row[f"{side}_rest_days"]         = f.get("rest_days")

            # Injuries, both ESPN CSV and demo data use "team_abbr" column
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
        # Athena, already-joined mart table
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
            # older mart snapshots predate the playoff metadata columns
            for k in ("season_type", "game_note", "series_summary",
                      "home_score", "away_score", "home_rest_days", "away_rest_days"):
                r.setdefault(k, "")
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
            home_rest_days=row.get("home_rest_days"),
            away_rest_days=row.get("away_rest_days"),
        )
        row["ml_home_pct"]   = pred["home_win_pct"]
        row["ml_away_pct"]   = pred["away_win_pct"]
        row["ml_confidence"] = pred["confidence"]
        row["ml_signals"]    = pred["signals"]
        row["ml_edge"]       = pred["edge"]

        # translate the probability gap into something actionable
        ml_h, ml_a = row.get("moneyline_home"), row.get("moneyline_away")
        p_home = pred["home_win_pct"] / 100.0
        row["ev_home"]    = expected_value(p_home, ml_h)
        row["ev_away"]    = expected_value(1.0 - p_home, ml_a)
        row["kelly_home"] = kelly_fraction(p_home, ml_h)
        row["kelly_away"] = kelly_fraction(1.0 - p_home, ml_a)

    return enriched


# Header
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
          <div class="top-title">🏀 NBA Game Day Intelligence</div>
          <div>
            <div class="top-date">{now.strftime("%A, %B %d, %Y")}</div>
            <div class="top-sub">{n} {word} on the Slate</div>
          </div>
          <span class="pill {css}">{label}</span>
        </div>""",
        unsafe_allow_html=True,
    )


# Per-card tab content
def _tab_overview(g):
    h_out = g.get("home_players_out", 0)
    a_out = g.get("away_players_out", 0)
    h_q   = g.get("home_players_questionable", 0)
    a_q   = g.get("away_players_questionable", 0)
    total = h_out + a_out + h_q + a_q

    # Badges row
    badge_html = ""
    if total == 0:
        badge_html += "<span class='badge b-green'>All Clear</span>&nbsp;"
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
        (c1, "Spread",    _fmt_spread(g.get("spread_away"))),
        (c2, "O/U",       _fmt_total(g.get("total_over"))),
        (c3, f"{away} ML", _fmt_ml(g.get("moneyline_away"))),
        (c4, f"{home} ML", _fmt_ml(g.get("moneyline_home"))),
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
    ml_h    = _num(g.get("moneyline_home"))
    implied = implied_probability_from_moneyline(ml_h) * 100 if ml_h is not None else 50
    model   = g.get("ml_home_pct", 50)
    diff    = model - implied
    diff_color = "#3fb950" if diff > 0 else "#f85149"

    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown(f"<div class='sp'><div class='sp-label'>Market Win%</div><div class='sp-val'>{implied:.1f}%</div></div>", unsafe_allow_html=True)
    with m2:
        st.markdown(f"<div class='sp'><div class='sp-label'>Model Win%</div><div class='sp-val'>{model:.1f}%</div></div>", unsafe_allow_html=True)
    with m3:
        st.markdown(f"<div class='sp'><div class='sp-label'>Edge</div><div class='sp-val' style='color:{diff_color}'>{diff:+.1f}%</div></div>", unsafe_allow_html=True)

    # Edge callout
    edge = g.get("ml_edge")
    if edge:
        d   = g.get("home_team") if edge["direction"] == "home" else g.get("away_team")
        conf = g.get("ml_confidence", 0)
        st.markdown(
            f"<div class='edge-strip'><strong>{edge['label']} Edge</strong> on {d}: "
            f"+{edge['magnitude']}% vs market &nbsp;·&nbsp; confidence {conf:.0%}</div>",
            unsafe_allow_html=True,
        )

    # Expected value: what the probability gap is worth at the posted odds
    side = None
    if isinstance(g.get("ev_home"), (int, float)) and g["ev_home"] > 0:
        side = ("home", g["ev_home"], g.get("kelly_home", 0))
    elif isinstance(g.get("ev_away"), (int, float)) and g["ev_away"] > 0:
        side = ("away", g["ev_away"], g.get("kelly_away", 0))

    st.markdown("<div class='sec'>Expected Value · Per $100 Stake</div>", unsafe_allow_html=True)
    e1, e2, e3 = st.columns(3)
    ev_h, ev_a = g.get("ev_home"), g.get("ev_away")
    with e1:
        v = f"${ev_a:+.2f}" if isinstance(ev_a, (int, float)) else "—"
        st.markdown(f"<div class='sp'><div class='sp-label'>{away} ML</div><div class='sp-val'>{v}</div></div>", unsafe_allow_html=True)
    with e2:
        v = f"${ev_h:+.2f}" if isinstance(ev_h, (int, float)) else "—"
        st.markdown(f"<div class='sp'><div class='sp-label'>{home} ML</div><div class='sp-val'>{v}</div></div>", unsafe_allow_html=True)
    with e3:
        if side:
            v = f"{side[2]:.1%} ({home if side[0] == 'home' else away})"
        else:
            v = "Pass"
        st.markdown(f"<div class='sp'><div class='sp-label'>¼-Kelly Stake</div><div class='sp-val'>{v}</div></div>", unsafe_allow_html=True)
    st.caption("EV uses the model probability against the posted moneyline. "
               "Negative on both sides means the vig outweighs any model edge — no bet.")


def _tab_injuries(g):
    home, away = g.get("home_abbr", ""), g.get("away_abbr", "")
    h_out = g.get("home_players_out", 0); a_out = g.get("away_players_out", 0)
    h_q   = g.get("home_players_questionable", 0); a_q = g.get("away_players_questionable", 0)

    if h_out + a_out + h_q + a_q == 0:
        st.markdown("<span class='badge b-green'>All Clear: No significant injuries reported</span>", unsafe_allow_html=True)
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


# Game card
def _team_logo_url(team_id):
    try:
        tid = int(team_id)
    except (ValueError, TypeError):
        tid = 1610612747
    return f"https://cdn.nba.com/logos/nba/{tid}/primary/L/logo.svg"


def render_game_card(g):
    home_abbr = g.get("home_abbr", "")
    away_abbr = g.get("away_abbr", "")
    home_id   = g.get("home_team_id", 0)
    away_id   = g.get("away_team_id", 0)
    tip       = g.get("game_status", "TBD")
    away_pct  = g.get("ml_away_pct", 50)
    home_pct  = g.get("ml_home_pct", 50)
    home_logo = _team_logo_url(home_id)
    away_logo = _team_logo_url(away_id)

    # completed games show the final score under the status
    score_html = ""
    hs, as_ = g.get("home_score"), g.get("away_score")
    if "final" in str(tip).lower() and pd.notna(hs) and pd.notna(as_) and str(hs).strip():
        try:
            score_html = f"<div class='final-score'>{int(float(as_))}–{int(float(hs))}</div>"
        except (ValueError, TypeError):
            pass

    with st.container(border=True):
        note = str(g.get("game_note") or "").strip()
        if _is_postseason(g) and note:
            series = _normalize_series(str(g.get("series_summary") or "")).strip()
            tag = f"🏆 {note}" + (f" · {series}" if series else "")
            st.markdown(f"<div class='playoff-tag'>{tag}</div>", unsafe_allow_html=True)
        # Pure-HTML matchup header — no nested columns so nothing gets clipped
        st.markdown(
            f"""<div class="matchup-row">
              <div class="team-side away">
                <img class="team-logo" src="{away_logo}" alt="{away_abbr}">
                <div class="team-info">
                  <div class="team-abbr">{away_abbr}</div>
                  <div class="team-city">{g.get('away_team', away_abbr)}</div>
                </div>
              </div>
              <div class="vs-center">
                <div class="at-sign">@</div>
                <div class="tip-time">{tip}</div>
                {score_html}
              </div>
              <div class="team-side home">
                <img class="team-logo" src="{home_logo}" alt="{home_abbr}">
                <div class="team-info">
                  <div class="team-abbr">{home_abbr}</div>
                  <div class="team-city">{g.get('home_team', home_abbr)}</div>
                  <div class="home-tag">Home</div>
                </div>
              </div>
            </div>""",
            unsafe_allow_html=True,
        )

        # Win probability bar
        st.plotly_chart(
            _prob_bar_chart(away_abbr, home_abbr, away_pct, home_pct),
            use_container_width=True,
            config={"displayModeBar": False},
        )

        # Detail tabs
        t1, t2, t3, t4 = st.tabs(["Overview", "Betting", "Injuries", "Form"])
        with t1: _tab_overview(g)
        with t2: _tab_betting(g)
        with t3: _tab_injuries(g)
        with t4: _tab_form(g)


# Analytics section, full-width charts below the cards
def render_analytics(games: list):
    st.markdown("---")
    st.markdown("### Slate Analytics")

    col_a, col_b = st.columns(2)

    with col_a:
        fig = _market_vs_model_chart(games)
        if fig:
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            st.markdown("<div class='chart-note'>Blue = what the betting market implies about the home team's "
                        "chances. Purple = this model's number. Gaps between the pair are potential value.</div>",
                        unsafe_allow_html=True)

    with col_b:
        fig = _edge_chart(games)
        if fig:
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            st.markdown("<div class='chart-note'>Each bar is one game. The further a bar extends, the more the "
                        "model thinks that team is undervalued by the market.</div>",
                        unsafe_allow_html=True)

    fig = _form_chart(games)
    if fig:
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        st.markdown("<div class='chart-note'>Average point margin over each team's last five games. "
                    "Green teams are winning their recent games comfortably; red teams are losing theirs.</div>",
                    unsafe_allow_html=True)


def render_model_performance():
    """Backtest results panel, shown when models/backtest.py has been run."""
    summary_path = os.path.join(DATA_DIR, "backtest_summary.csv")
    games_path   = os.path.join(DATA_DIR, "backtest_games.csv")
    if not os.path.exists(summary_path):
        return

    try:
        s = pd.read_csv(summary_path).iloc[0]
    except Exception:
        return

    st.markdown("---")
    st.markdown("### Model Performance")
    st.caption(f"Validated on {int(s['games_scored'])} completed games over the last "
               f"{int(s['window_days'])} days (form + home court + rest signal, no market data). "
               f"Generated {s['generated_at']} by `models/backtest.py`.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Model accuracy", f"{s['model_accuracy']:.1%}",
              delta=f"+{(s['model_accuracy'] - s['baseline_home']) * 100:.1f} pp vs home baseline")
    c2.metric("Brier score", f"{s['brier_score']:.4f}", delta="0.25 = coin flip", delta_color="off")
    c3.metric("Always pick home", f"{s['baseline_home']:.1%}")
    c4.metric("Pick better net rtg", f"{s['baseline_net_rtg']:.1%}")

    if os.path.exists(games_path):
        try:
            bt = pd.read_csv(games_path)
            bins = pd.cut(bt["model_home_prob"], [0, 0.4, 0.5, 0.6, 0.7, 1.0])
            calib = bt.groupby(bins, observed=True).agg(
                predicted=("model_home_prob", "mean"),
                actual=("home_won", "mean"),
                games=("home_won", "size"),
            ).reset_index(drop=True)

            fig = go.Figure()
            labels = ["<40%", "40-50%", "50-60%", "60-70%", ">70%"][:len(calib)]
            fig.add_trace(go.Bar(name="Predicted", x=labels, y=calib["predicted"] * 100,
                                 marker_color="#bc8cff", cliponaxis=False,
                                 text=[f"{v*100:.0f}%" for v in calib["predicted"]],
                                 textposition="outside", textfont=dict(size=10, color="#c9d1d9")))
            fig.add_trace(go.Bar(name="Actual", x=labels, y=calib["actual"] * 100,
                                 marker_color="#3fb950", cliponaxis=False,
                                 text=[f"{v*100:.0f}%" for v in calib["actual"]],
                                 textposition="outside", textfont=dict(size=10, color="#c9d1d9")))
            fig.update_layout(
                **_PLOTLY_BASE,
                barmode="group", height=300,
                title=dict(text="Calibration: Predicted vs Actual Home Win Rate",
                           font=dict(size=13, color="#8b949e"), x=0),
                yaxis=dict(title="Home win %", range=[0, 100], ticksuffix="%", **_AXIS),
                xaxis=dict(title="Predicted probability bucket", **_AXIS),
                legend=dict(orientation="h", y=1.12, x=1, xanchor="right",
                            font=dict(size=11, color="#8b949e"), bgcolor="rgba(0,0,0,0)"),
                margin=dict(l=0, r=0, t=48, b=0),
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            st.markdown("<div class='chart-note'>A well-calibrated model's bars match within each bucket: "
                        "games it calls at 60-70% should land around 65%. This is what separates a "
                        "probability model from a hot take.</div>", unsafe_allow_html=True)
        except Exception:
            pass


# Model details section
def render_model_section(games: list):
    with st.expander("Model Details & Signal Breakdown", expanded=False):
        st.markdown("""
**Three-layer signal blend**

| Layer | Weight | Source |
|---|---|---|
| Spread → probability | 65% | Logistic function calibrated on NBA historical data |
| Moneyline implied prob | 35% | Vig-removed DraftKings odds |
| Form + injury adjustments | ±10% additive | Last-5 net rating delta · players out |
| Rest / back-to-back | ±1.5% additive | Days since each team's last game |

The model flags an **edge** when its adjusted probability diverges from the raw market implied probability by more than 3%, and converts that edge into expected value per $100 at the posted moneyline.
        """)
        st.markdown("---")
        for g in games:
            matchup = f"{g.get('away_abbr','')} @ {g.get('home_abbr','')}"
            signals = g.get("ml_signals", {})
            conf    = g.get("ml_confidence", 0)
            lbl     = "High" if conf > 0.3 else "Medium" if conf > 0.15 else "Low"
            with st.expander(f"{matchup}  ·  model: **{g.get('ml_home_pct',50)}%** home  ·  confidence: {lbl}"):
                s1, s2, s3, s4 = st.columns(4)
                with s1:
                    st.metric("Spread signal",  f"{signals.get('spread', 0.5):.1%}")
                with s2:
                    st.metric("ML signal",      f"{signals.get('moneyline', 0.5):.1%}")
                with s3:
                    adj = signals.get("form_adjustment", 0)
                    st.metric("Form adj", f"{adj:+.1%}", delta=f"{adj:+.1%}",
                              delta_color="normal" if adj >= 0 else "inverse")
                with s4:
                    radj = signals.get("rest_adjustment", 0)
                    st.metric("Rest adj", f"{radj:+.1%}", delta=f"{radj:+.1%}",
                              delta_color="normal" if radj >= 0 else "inverse")


# Main
def main():
    data, source = load_data()
    games = enrich_with_predictions(data, source)

    if not games:
        st.warning("No games scheduled today. Check back tomorrow!")
        return

    render_header(games, source)
    render_playoff_banner(games)
    render_slate_summary(games)

    if len(games) == 1:
        # a lone game (playoff nights) gets a centered card, not half the row
        _, mid, _ = st.columns([1, 2, 1])
        with mid:
            render_game_card(games[0])
    else:
        for i in range(0, len(games), 2):
            pair = games[i : i + 2]
            cols = st.columns(2)
            for col, g in zip(cols, pair):
                with col:
                    render_game_card(g)

    render_analytics(games)
    render_model_performance()
    render_model_section(games)


if __name__ == "__main__":
    main()
