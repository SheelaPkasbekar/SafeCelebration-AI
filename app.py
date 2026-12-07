import os
import sqlite3
from datetime import datetime, date, time, timedelta
import streamlit as st
import pandas as pd

st.set_page_config(page_title="SafeCelebration AI", page_icon="🛡️", layout="wide")
DB_PATH = os.getenv("DB_PATH", "safec elebration.db".replace(" ", ""))

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS guests(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT NOT NULL,
            party_size INTEGER NOT NULL, destination TEXT, transport TEXT NOT NULL,
            departure TEXT, driver_needed INTEGER DEFAULT 0, notes TEXT,
            created_at TEXT NOT NULL, arrival_confirmed INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS drivers(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT,
            vehicle TEXT, destination TEXT, available INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS assignments(
            id INTEGER PRIMARY KEY AUTOINCREMENT, guest_id INTEGER NOT NULL,
            driver_id INTEGER NOT NULL, status TEXT DEFAULT 'Proposed',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS alerts(
            id INTEGER PRIMARY KEY AUTOINCREMENT, guest_name TEXT NOT NULL,
            phone TEXT, emergency_type TEXT NOT NULL, location TEXT,
            details TEXT, status TEXT DEFAULT 'Open', created_at TEXT NOT NULL
        );
        """)

def rows(query, params=()):
    with db() as c:
        return [dict(r) for r in c.execute(query, params).fetchall()]

def execute(query, params=()):
    with db() as c:
        cur = c.execute(query, params)
        c.commit()
        return cur.lastrowid

init_db()

st.title("🛡️ SafeCelebration AI")
st.caption("Event Safety • Smart Transport • Guest Wellbeing")
st.info("A demonstration coordination platform for hotels and event organisers. It supports organiser follow-up; it does not dispatch emergency services or guarantee driver availability.")

with st.sidebar:
    st.header("Event control")
    event_name = st.text_input("Event / venue name", "New Year's Eve Celebration")
    st.caption("Demo mode · Sample records stay in this app's local database.")
    page = st.radio("Navigate", ["Overview", "Guest registration", "Driver management", "Transport allocation", "SOS assistance", "Safe arrival"])

if page == "Overview":
    guests = rows("SELECT * FROM guests ORDER BY id DESC")
    drivers = rows("SELECT * FROM drivers")
    alerts = rows("SELECT * FROM alerts WHERE status != 'Resolved' ORDER BY id DESC")
    assignments = rows("SELECT * FROM assignments")
    total = len(guests)
    driver_requests = sum(int(g["driver_needed"]) for g in guests)
    confirmed = sum(int(g["arrival_confirmed"]) for g in guests)
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Registered guests", total)
    c2.metric("Driver requests", driver_requests)
    c3.metric("Available drivers", sum(int(d["available"]) for d in drivers))
    c4.metric("Open SOS alerts", len(alerts))
    st.subheader(f"{event_name} · Operations overview")
    a,b = st.columns(2)
    with a:
        st.markdown("#### Latest guest registrations")
        st.dataframe(pd.DataFrame(guests)[["name","party_size","transport","destination","departure"]] if guests else pd.DataFrame(), use_container_width=True, hide_index=True)
    with b:
        st.markdown("#### Priority SOS alerts")
        st.dataframe(pd.DataFrame(alerts)[["guest_name","emergency_type","location","status","created_at"]] if alerts else pd.DataFrame(), use_container_width=True, hide_index=True)
    st.markdown("#### Journey follow-up")
    pending = [g for g in guests if not g["arrival_confirmed"] and g["departure"]]
    st.write(f"{len(pending)} journey(s) are awaiting arrival confirmation.")
    st.caption("Organisers should contact guests using their established event procedures. Do not rely on this demo app as the sole emergency channel.")

elif page == "Guest registration":
    st.subheader("Register a guest")
    with st.form("guest_form", clear_on_submit=True):
        name = st.text_input("Guest full name *")
        phone = st.text_input("Mobile number *")
        party = st.number_input("Party size", 1, 30, 1)
        destination = st.text_input("Destination / drop-off area")
        transport = st.selectbox("Transport plan", ["Own car", "Taxi / rideshare", "Hotel pickup", "Request designated driver", "Other"])
        departure = st.text_input("Expected departure time (e.g. 01:30 AM)")
        driver_needed = st.checkbox("I need the organiser to arrange a designated driver")
        notes = st.text_area("Special transport or accessibility notes")
        submitted = st.form_submit_button("Register guest", type="primary")
    if submitted:
        if not name.strip() or not phone.strip():
            st.error("Please provide the guest name and mobile number.")
        else:
            execute("""INSERT INTO guests(name,phone,party_size,destination,transport,departure,driver_needed,notes,created_at)
            VALUES(?,?,?,?,?,?,?,?,?)""", (name.strip(),phone.strip(),party,destination.strip(),transport,departure.strip(),int(driver_needed),notes.strip(),datetime.now().isoformat(timespec="minutes")))
            st.success("Guest registered successfully.")
    st.markdown("#### Guest list")
    data = rows("SELECT id,name,phone,party_size,destination,transport,departure,driver_needed,arrival_confirmed FROM guests ORDER BY id DESC")
    st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)

elif page == "Driver management":
    st.subheader("Driver availability")
    with st.form("driver_form", clear_on_submit=True):
        name = st.text_input("Driver name *")
        phone = st.text_input("Contact number")
        vehicle = st.text_input("Vehicle / registration")
        destination = st.text_input("Areas or destinations covered")
        add = st.form_submit_button("Add driver", type="primary")
    if add:
        if name.strip():
            execute("INSERT INTO drivers(name,phone,vehicle,destination,available) VALUES(?,?,?,?,1)",(name.strip(),phone.strip(),vehicle.strip(),destination.strip()))
            st.success("Driver added.")
        else: st.error("Driver name is required.")
    drivers = rows("SELECT * FROM drivers ORDER BY name")
    if drivers:
        st.dataframe(pd.DataFrame(drivers), use_container_width=True, hide_index=True)
        driver_options = {f'{d["name"]} · {d["vehicle"] or "Vehicle not specified"} (ID {d["id"]})': d["id"] for d in drivers}
        selected = st.selectbox("Update driver availability", list(driver_options))
        current = next(d for d in drivers if d["id"] == driver_options[selected])
        available = st.toggle("Available for assignment", value=bool(current["available"]))
        if st.button("Save availability"):
            execute("UPDATE drivers SET available=? WHERE id=?",(int(available),current["id"]))
            st.success("Availability updated. Refresh the page to see the latest status.")
    else:
        st.info("No drivers added yet. Add a driver to begin allocation.")

elif page == "Transport allocation":
    st.subheader("Driver matching")
    requests = rows("SELECT * FROM guests WHERE driver_needed=1 ORDER BY id DESC")
    drivers = rows("SELECT * FROM drivers WHERE available=1 ORDER BY name")
    if not requests:
        st.info("No guests have requested a designated driver yet.")
    else:
        guest_map = {f'{g["name"]} · {g["destination"] or "Destination not provided"} · {g["departure"] or "Time not provided"} (Guest {g["id"]})':g for g in requests}
        chosen_guest_label = st.selectbox("Select guest request", list(guest_map))
        guest = guest_map[chosen_guest_label]
        if drivers:
            def score(d):
                dest = (guest["destination"] or "").lower()
                coverage = (d["destination"] or "").lower()
                return 2 if dest and coverage and (dest in coverage or coverage in dest) else 1 if not dest or not coverage else 0
            ranked = sorted(drivers, key=score, reverse=True)
            st.markdown("**Suggested available drivers**")
            st.caption("Suggestions use destination text matching and availability only. Confirm timing, licence, vehicle suitability and consent with the driver before assigning.")
            for d in ranked:
                st.write(f'**{d["name"]}** · {d["vehicle"] or "Vehicle not specified"} · Coverage: {d["destination"] or "Not specified"}')
            driver_map = {f'{d["name"]} · {d["vehicle"] or "Vehicle not specified"} (ID {d["id"]})':d for d in ranked}
            choice = st.selectbox("Choose driver to propose", list(driver_map))
            if st.button("Create driver assignment", type="primary"):
                d = driver_map[choice]
                execute("INSERT INTO assignments(guest_id,driver_id,status,created_at) VALUES(?,?,?,?)",(guest["id"],d["id"],"Proposed",datetime.now().isoformat(timespec="minutes")))
                st.success("Assignment proposal created. Organiser must confirm with the driver and guest.")
        else:
            st.warning("No available drivers. Add drivers in Driver management.")
    st.markdown("#### Assignment register")
    ass = rows("""SELECT a.id,g.name AS guest,d.name AS driver,a.status,a.created_at
                  FROM assignments a JOIN guests g ON g.id=a.guest_id JOIN drivers d ON d.id=a.driver_id ORDER BY a.id DESC""")
    if ass:
        st.dataframe(pd.DataFrame(ass), use_container_width=True, hide_index=True)
        ids = {f'Assignment {a["id"]} · {a["guest"]} → {a["driver"]}':a["id"] for a in ass}
        selected = st.selectbox("Update assignment status", list(ids))
        status = st.selectbox("Status", ["Proposed","Confirmed","Completed","Cancelled"])
        if st.button("Update assignment"):
            execute("UPDATE assignments SET status=? WHERE id=?",(status,ids[selected]))
            st.success("Assignment status updated.")

elif page == "SOS assistance":
    st.subheader("Emergency assistance request")
    st.warning("For immediate danger or a medical emergency, contact local emergency services directly. This form only alerts the event organiser and is not an emergency dispatch service.")
    with st.form("sos_form", clear_on_submit=True):
        guest_name = st.text_input("Guest name *")
        phone = st.text_input("Contact number")
        emergency = st.selectbox("Type of assistance", ["Medical assistance","Unsafe / stranded guest","Transport emergency","Lost / separated person","Security concern","Other"])
        location = st.text_input("Current location / venue area")
        details = st.text_area("Brief details")
        submit_sos = st.form_submit_button("Raise SOS alert", type="primary")
    if submit_sos:
        if not guest_name.strip():
            st.error("Please enter the guest name.")
        else:
            execute("INSERT INTO alerts(guest_name,phone,emergency_type,location,details,status,created_at) VALUES(?,?,?,?,?,?,?)",
                    (guest_name.strip(),phone.strip(),emergency,location.strip(),details.strip(),"Open",datetime.now().isoformat(timespec="minutes")))
            st.error("SOS alert recorded for organiser attention.")
    alerts = rows("SELECT * FROM alerts ORDER BY id DESC")
    st.markdown("#### SOS alert register")
    if alerts:
        st.dataframe(pd.DataFrame(alerts), use_container_width=True, hide_index=True)
        alert_map = {f'Alert {a["id"]} · {a["guest_name"]} · {a["emergency_type"]}':a["id"] for a in alerts}
        selected = st.selectbox("Select alert to update", list(alert_map))
        status = st.selectbox("Alert status", ["Open","Acknowledged","In progress","Resolved"])
        if st.button("Update SOS status"):
            execute("UPDATE alerts SET status=? WHERE id=?",(status,alert_map[selected]))
            st.success("Alert status updated.")

elif page == "Safe arrival":
    st.subheader("Safe arrival confirmation")
    guests = rows("SELECT * FROM guests ORDER BY id DESC")
    if not guests:
        st.info("No guests are registered yet.")
    else:
        guest_map = {f'{g["name"]} · {g["phone"]} · Guest {g["id"]}':g for g in guests}
        chosen = st.selectbox("Select guest", list(guest_map))
        guest = guest_map[chosen]
        st.write(f'**Destination:** {guest["destination"] or "Not provided"}')
        st.write(f'**Expected departure:** {guest["departure"] or "Not provided"}')
        st.write(f'**Arrival status:** {"Confirmed" if guest["arrival_confirmed"] else "Awaiting confirmation"}')
        if not guest["arrival_confirmed"] and st.button("Confirm safe arrival", type="primary"):
            execute("UPDATE guests SET arrival_confirmed=1 WHERE id=?",(guest["id"],))
            st.success("Safe arrival recorded.")
        elif guest["arrival_confirmed"]:
            st.success("This guest's safe arrival has already been confirmed.")
    st.markdown("#### Journeys awaiting confirmation")
    pending = [g for g in guests if not g["arrival_confirmed"]]
    st.dataframe(pd.DataFrame(pending)[["name","phone","destination","departure","transport"]] if pending else pd.DataFrame(), use_container_width=True, hide_index=True)

st.divider()
st.caption("SafeCelebration AI · Prototype for event organiser coordination · Use verified staff procedures and emergency services for real incidents.")
