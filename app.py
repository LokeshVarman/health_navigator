"""
Health Navigator (Open Data Edition)
- Uses disease.sh for live COVID data (open API)
- Uses Health.gov "health topics" (open) for simple tips (fallback)
- Includes an offline Symptom -> Specialist mapping for quick suggestions
- Designed for fast deploy to Streamlit Cloud (no API keys required)
"""

import streamlit as st
import requests
import json
from datetime import datetime, timedelta
import pandas as pd
from functools import lru_cache
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

# ----------------- Config -----------------
st.set_page_config(page_title="Health Navigator (Open Data)", page_icon="🚑", layout="centered")
SPECIALIST_MAP_PATH = "specialist_map.json"

# ----------------- Utilities -----------------
@lru_cache(maxsize=1)
def load_specialist_map():
    with open(SPECIALIST_MAP_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def human_num(n):
    try:
        return f"{int(n):,}"
    except:
        return str(n)

# Simple function to fetch disease.sh country data
def fetch_country_covid(country):
    url = f"https://disease.sh/v3/covid-19/countries/{country}?strict=true"
    r = requests.get(url, timeout=10)
    if r.status_code == 200:
        return r.json()
    return None

# Fetch historical data for plotting
def fetch_country_history(country, days=90):
    url = f"https://disease.sh/v3/covid-19/historical/{country}?lastdays={days}"
    r = requests.get(url, timeout=10)
    if r.status_code == 200:
        return r.json()
    return None

# Health.gov - Health Topics (sample; fallback if available)
def fetch_healthgov_topics():
    """Fetch all health topics from MyHealthfinder API."""
    url = "https://odphp.health.gov/myhealthfinder/api/v4/itemlist.json?Type=topic"
    try:
        r = requests.get(url, timeout=10)
        data = r.json()
        # Correct path to topics
        items = data.get("Result", {}).get("Items", {}).get("Item", [])
        return items
    except Exception:
        return []
    return []

def fetch_healthgov_topic_details(topic_id):
    """Fetch details for a specific topic by TopicId."""
    url = f"https://odphp.health.gov/myhealthfinder/api/v4/topicsearch.json?TopicId={topic_id}"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            return r.json().get("Items", [])
    except:
        return []
    return []

def fetch_preventive_services(age, sex, pregnant=None, sexually_active=None, tobacco_use=None):
    """Fetch personalized preventive services from MyHealthfinder API."""
    url = f"https://odphp.health.gov/myhealthfinder/api/v4/myhealthfinder.json?age={age}&sex={sex}"
    if pregnant is not None:
        url += f"&pregnant={pregnant}"
    if sexually_active is not None:
        url += f"&sexuallyActive={sexually_active}"
    if tobacco_use is not None:
        url += f"&tobaccoUse={tobacco_use}"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            return r.json().get("Result", {})
    except:
        return {}
    return {}

# Create a small shareable PNG card of result
def create_share_card(title, subtitle, note, watermark="#Lokesh"):
    # Create a simple image card
    w, h = 800, 420
    img = Image.new("RGB", (w, h), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        # Use a common font; Streamlit cloud may not have custom fonts
        title_font = ImageFont.truetype("DejaVuSans-Bold.ttf", 36)
        subtitle_font = ImageFont.truetype("DejaVuSans.ttf", 24)
        small_font = ImageFont.truetype("DejaVuSans.ttf", 18)
    except:
        title_font = ImageFont.load_default()
        subtitle_font = ImageFont.load_default()
        small_font = ImageFont.load_default()

    margin = 40
    draw.text((margin, 50), title, font=title_font, fill=(20, 20, 20))
    draw.text((margin, 120), subtitle, font=subtitle_font, fill=(40, 40, 40))
    draw.text((margin, 200), note, font=small_font, fill=(80, 80, 80))
    # watermark
    draw.text((w - 220, h - 40), watermark, font=small_font, fill=(180, 180, 180))
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    buffered.seek(0)
    return buffered

# ----------------- UI -----------------
st.title("🚑 Health Navigator — Open Data Edition")
st.markdown(
    """
A quick tool combining **open public health APIs** with a simple Symptom → Specialist layer.
- Live COVID stats (disease.sh)  
- Symptom → Specialist (offline mapping)  
- Healthgov topic lookup (if available)

**Note:** This is *informational only*, not a medical diagnosis. Always consult a healthcare professional.
"""
)

# Layout: left column for inputs, right column for results + share
left, right = st.columns([2, 1])

with left:
    st.header("1) Live disease data (open APIs)")
    country_input = st.text_input("Enter country name (e.g., India, USA, Brazil)", value="India")
    col1, col2 = st.columns([3,1])
    with col2:
        refresh = st.button("Get Stats")

    if refresh:
        country = country_input.strip()
        if not country:
            st.warning("Please enter a country name.")
        else:
            st.info(f"Fetching latest COVID stats for {country}...")
            data = fetch_country_covid(country)
            if not data:
                st.error("Could not fetch data. Try full country name (e.g., United Kingdom) or try again later.")
            else:
                st.subheader(f"COVID-19 — {data.get('country')}")
                st.write(f"Updated: {datetime.fromtimestamp(data.get('updated', 0)/1000).strftime('%Y-%m-%d %H:%M') if data.get('updated') else 'N/A'}")
                st.metric("Total cases", human_num(data.get("cases", "N/A")), delta=None)
                st.metric("Active cases", human_num(data.get("active", "N/A")), delta=None)
                st.metric("Total deaths", human_num(data.get("deaths", "N/A")), delta=None)
                st.metric("Total recovered", human_num(data.get("recovered", "N/A")), delta=None)
                st.write("---")

                # Fetch history for small trend chart
                hist = fetch_country_history(country, days=90)
                if hist and "timeline" in hist:
                    timeline = hist.get("timeline", {})
                    cases = timeline.get("cases", {})
                    df = pd.DataFrame({
                        "date": list(cases.keys()),
                        "cases": list(cases.values())
                    })
                    df['date'] = pd.to_datetime(df['date'])
                    df = df.sort_values('date')
                    df['new_cases'] = df['cases'].diff().fillna(0)
                    st.line_chart(df.set_index('date')['new_cases'])

    st.markdown("---")
    st.header("2) Symptom → Specialist (fast lookup)")
    st.markdown("Select a common symptom or type your own. We'll suggest which specialist to consult (simple offline mapping).")
    mapping = load_specialist_map()
    symptom_list = sorted({k.title() for k in mapping.keys()})
    symptom_choice = st.selectbox("Choose a common symptom (or type below):", ["-- pick from list --"] + symptom_list)
    symptom_custom = st.text_input("Or type a symptom (e.g., 'shortness of breath')")

    if st.button("Suggest Specialist"):
        text = symptom_custom.strip() if symptom_custom.strip() else (symptom_choice if symptom_choice != "-- pick from list --" else "")
        if not text:
            st.warning("Please select or type a symptom.")
        else:
            # normalize
            key = text.lower()
            # try exact and substring matches
            specialist = mapping.get(key)
            if not specialist:
                # substring match
                found = None
                for k,v in mapping.items():
                    if k in key or key in k:
                        found = v
                        break
                specialist = found or "General Physician"
            st.success(f"For **{text.title()}**, suggested specialist: **{specialist}**")
            note = f"Symptom: {text.title()}  •  Specialist: {specialist}"
            card = create_share_card("Health Navigator", f"{text.title()} → {specialist}", "Informational only. #Lokesh")
            st.image(card)

    st.markdown("---")

    st.header("3) Quick health tips (Health.gov)")
    st.markdown("Select a health topic from the live MyHealthfinder API, or search for personalized preventive services.")

    # Fetch topics once and cache
    @st.cache_data
    def get_topics():
        return fetch_healthgov_topics()

    topics = get_topics()
    topic_options = [(t.get("Title", "Unknown"), t.get("Id")) for t in topics]
    topic_dict = {title: tid for title, tid in topic_options if tid}

    topic_choice = st.selectbox("Choose a health topic:", ["-- Select topic --"] + list(topic_dict.keys()))
    if st.button("Get Topic Details"):
        if topic_choice != "-- Select topic --":
            st.info("Fetching topic details...")
            details = fetch_healthgov_topic_details(topic_dict[topic_choice])
            if details:
                first = details[0]
                title = first.get("Title", "Health Topic")
                st.subheader(title)
                summary = first.get("ShortDescription") or first.get("Description") or "See official guidance."
                st.write(summary)
            else:
                st.warning("No details found for this topic.")
        else:
            st.warning("Please select a topic.")

    st.markdown("---")
    st.header("4) Personalized Preventive Services (MyHealthfinder)")
    with st.form("preventive_form"):
        col1, col2 = st.columns(2)
        with col1:
            age = st.number_input("Age", min_value=0, max_value=120, value=30)
            sex = st.selectbox("Sex", ["female", "male"])
        with col2:
            pregnant = st.selectbox("Pregnant?", ["no", "yes", "n/a"])
            sexually_active = st.selectbox("Sexually active?", ["yes", "no", "n/a"])
            tobacco_use = st.selectbox("Tobacco use?", ["no", "yes", "n/a"])
        submitted = st.form_submit_button("Get Preventive Services")
    if submitted:
        st.info("Fetching personalized preventive services...")
        preg = None if pregnant == "n/a" else pregnant
        sex_act = None if sexually_active == "n/a" else sexually_active
        tob = None if tobacco_use == "n/a" else tobacco_use
        result = fetch_preventive_services(age, sex, preg, sex_act, tob)
        if result:
            st.subheader("Recommended Topics & Tools:")
            # Show summary if available
            summary = result.get("Summary") or result.get("Description")
            if summary:
                st.write(summary)
            # List topics
            topics = result.get("Topics", [])
            for t in topics:
                st.markdown(f"**{t.get('Title', 'Topic')}**: {t.get('Description', '')}")
        else:
            st.warning("No recommendations found for these details.")

with right:
    st.header("Share & Launch")
    st.markdown("Make a short card (PNG) to share on LinkedIn. Use the generated image above or take a screenshot of this app.")
    st.info("Launch tip: post a 10–15s GIF of typing a symptom and the app suggesting a specialist. Add CTA: 'Try it — link in comments'.")

st.markdown("---")
st.caption("⚠️ This app is informational only. It is not a medical diagnosis tool. Always consult a qualified healthcare professional for medical advice.")
