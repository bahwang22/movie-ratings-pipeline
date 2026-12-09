"""
dashboard.py — Critics vs. Audiences: an interactive view of the pipeline's output.

Reads data/processed/movies.csv (written by run_pipeline.py) — it never calls an API.

    streamlit run dashboard.py

Scores are all on a 0-100 scale:
    audience = IMDb user rating (x10)
    critics  = Rotten Tomatoes Tomatometer (% of critics with a positive review)
    gap      = audience - critics   (positive = audiences liked it more)
"""

import plotly.express as px
import streamlit as st

from pipeline.save import load_movies
from pipeline.transform import genre_summary

# Diverging pair: the gap has a direction, so two opposite hues.
# Labels and hover text always say which side is which, so color is never the only cue.
AUDIENCE_SIDE = "Audiences liked it more"
CRITIC_SIDE = "Critics liked it more"
SIDE_COLORS = {AUDIENCE_SIDE: "#257de0", CRITIC_SIDE: "#ec4647"}
AXIS_COLOR = "#c2c2c2"
GRID_COLOR = "#e7e7e7"

st.set_page_config(page_title="Critics vs. Audiences", layout="wide")


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
@st.cache_data   # read the CSV once, not on every widget click
def get_movies():
    movies = load_movies()
    return movies.dropna(subset=["gap"])   # the gap needs BOTH scores


def side_of(gap):
    return AUDIENCE_SIDE if gap > 0 else CRITIC_SIDE


def style(fig):
    """Shared chart styling: quiet grid and axes, so the data stands out."""
    fig.update_layout(template="plotly_white", legend_title_text="",
                      legend=dict(orientation="h", y=1.1, x=0),
                      margin=dict(l=10, r=10, t=40, b=10))
    fig.update_xaxes(gridcolor=GRID_COLOR, linecolor=AXIS_COLOR, zeroline=False)
    fig.update_yaxes(gridcolor=GRID_COLOR, linecolor=AXIS_COLOR, zeroline=False)
    return fig


try:
    rated = get_movies()
except FileNotFoundError as e:
    st.error(str(e))
    st.stop()

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("Critics vs. Audiences")
st.markdown("**Do critics and audiences agree on movies, and for which genres do they "
            "disagree most?**")
st.caption("Audience = IMDb user rating · Critics = Rotten Tomatoes Tomatometer · "
           "both on 0–100 · Gap = audience − critics. "
           f"The {len(rated):,} most-voted movies per year on TMDB with both scores.")

# ---------------------------------------------------------------------------
# Filters — one row above the charts
# ---------------------------------------------------------------------------
all_genres = sorted({genre for genres in rated["genres"] for genre in genres})
first, last = int(rated["year"].min()), int(rated["year"].max())

col_years, col_genres, col_min = st.columns([2, 3, 1])
years = col_years.slider("Release year", first, last, (first, last))
chosen_genres = col_genres.multiselect("Genres", all_genres, placeholder="All genres")
min_movies = col_min.number_input("Min. movies per genre", min_value=1, max_value=100, value=10,
                                  help="Hide genres with too few movies to trust the average")

filtered = rated[rated["year"].between(*years)]
if chosen_genres:
    # keep a movie if ANY of its genres was chosen
    filtered = filtered[filtered["genres"].apply(lambda gs: any(g in chosen_genres for g in gs))]

if filtered.empty:
    st.warning("No movies match these filters.")
    st.stop()

# ---------------------------------------------------------------------------
# Headline numbers
# ---------------------------------------------------------------------------
k1, k2, k3, k4 = st.columns(4)
k1.metric("Movies", f"{len(filtered):,}")
k2.metric("Avg. audience score", f"{filtered['imdb'].mean():.1f}")
k3.metric("Avg. critic score", f"{filtered['rotten_tomatoes'].mean():.1f}")
k4.metric("Audiences liked it more", f"{(filtered['gap'] > 0).mean():.0%}",
          help="Share of movies where the IMDb score is higher than the Tomatometer")

# ---------------------------------------------------------------------------
# Chart 1: average gap by genre (the main answer)
# ---------------------------------------------------------------------------
summary = genre_summary(filtered, min_movies=min_movies)
if chosen_genres:
    summary = summary[summary["genre"].isin(chosen_genres)]
summary["side"] = summary["avg_gap"].apply(side_of)

st.subheader("Which genres do critics and audiences disagree on?")
if summary.empty:
    st.info("No genre has enough movies with these filters. Lower 'Min. movies per genre'.")
else:
    bar = px.bar(
        summary, x="avg_gap", y="genre", orientation="h", color="side",
        color_discrete_map=SIDE_COLORS,
        category_orders={"genre": list(summary["genre"])},   # keep sorted by gap
        custom_data=["avg_audience", "avg_critic", "movies"],
        labels={"avg_gap": "Average gap (audience − critics)", "genre": ""},
        height=max(320, 28 * len(summary)),
    )
    bar.update_traces(
        marker_line_width=0,
        hovertemplate="<b>%{y}</b><br>Gap: %{x:+.1f}<br>Audience: %{customdata[0]:.1f}"
                      "<br>Critics: %{customdata[1]:.1f}<br>Movies: %{customdata[2]}<extra></extra>",
    )
    bar.add_vline(x=0, line_color=AXIS_COLOR, line_width=1)
    st.plotly_chart(style(bar), width="stretch")

# ---------------------------------------------------------------------------
# Chart 2: every movie, critic score vs. audience score
# ---------------------------------------------------------------------------
st.subheader("Every movie: critic score vs. audience score")
st.caption("Points on the dashed line are movies where critics and audiences agree exactly. "
           "Above the line, audiences liked it more; below, critics did.")

movies_plot = filtered.assign(
    side=filtered["gap"].apply(side_of),
    genre_list=filtered["genres"].apply(", ".join),
)
scatter = px.scatter(
    movies_plot, x="rotten_tomatoes", y="imdb", color="side", color_discrete_map=SIDE_COLORS,
    hover_name="title", custom_data=["year", "gap", "genre_list"],
    labels={"rotten_tomatoes": "Critics (Rotten Tomatoes %)", "imdb": "Audience (IMDb × 10)"},
    height=520,
)
scatter.update_traces(
    marker=dict(size=8, opacity=0.7, line=dict(width=1, color="white")),
    hovertemplate="<b>%{hovertext}</b> (%{customdata[0]})<br>Critics: %{x:.0f} · "
                  "Audience: %{y:.0f}<br>Gap: %{customdata[1]:+.0f}<br>%{customdata[2]}<extra></extra>",
)
scatter.add_shape(type="line", x0=0, y0=0, x1=100, y1=100,
                  line=dict(color="#666666", width=1, dash="dash"))
scatter.update_xaxes(range=[0, 101])
scatter.update_yaxes(range=[0, 101])
st.plotly_chart(style(scatter), width="stretch")

# ---------------------------------------------------------------------------
# Biggest disagreements
# ---------------------------------------------------------------------------
st.subheader("Biggest disagreements")
columns = {"title": "Title", "year": "Year", "imdb": "Audience",
           "rotten_tomatoes": "Critics", "gap": "Gap"}
left, right = st.columns(2)
left.markdown(f"**{AUDIENCE_SIDE}**")
left.dataframe(filtered.nlargest(10, "gap")[list(columns)].rename(columns=columns),
               hide_index=True, width="stretch")
right.markdown(f"**{CRITIC_SIDE}**")
right.dataframe(filtered.nsmallest(10, "gap")[list(columns)].rename(columns=columns),
                hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# Table view + download
# ---------------------------------------------------------------------------
with st.expander("Genre table and all movies"):
    st.dataframe(summary.drop(columns="side"), hide_index=True, width="stretch")
    table = filtered.assign(genres=filtered["genres"].apply(", ".join))
    st.dataframe(table.drop(columns=["imdb_id", "release_date"]), hide_index=True, width="stretch")
    st.download_button("Download filtered movies (CSV)", table.to_csv(index=False),
                       file_name="movies_filtered.csv", mime="text/csv")
