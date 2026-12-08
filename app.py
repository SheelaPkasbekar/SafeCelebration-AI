
import os
import re
import sqlite3
from datetime import datetime

import streamlit as st
import pandas as pd
from google import genai


# ==================================================
# 1. CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="SafeCelebration AI",
    page_icon="🛡️",
    layout="wide"
)

DB_PATH = os.getenv(
    "DB_PATH",
    "safecelebration.db"
)

TRANSPORT_RATE = 1000


# ==================================================
# 2. GEMINI CONFIGURATION
# ==================================================

try:
    GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
    client = genai.Client(api_key=GEMINI_API_KEY)
    gemini_available = True
except Exception:
    client = None
    gemini_available = False


# ==================================================
# 3. VALIDATION
# ==================================================

def valid_indian_mobile(phone):
    phone = str(phone).strip()
    return bool(re.fullmatch(r"[6-9][0-9]{9}", phone))


# ==================================================
# 4. DATABASE
# ==================================================

def db():
    conn = sqlite3.connect(
        DB_PATH,
        check_same_thread=False
    )
    conn.row_factory = sqlite3.Row
    return conn


def rows(query, params=()):
    conn = db()
    try:
        return [
            dict(row)
            for row in conn.execute(query, params).fetchall()
        ]
    finally:
        conn.close()


def execute(query, params=()):
    conn = db()
    try:
        cur = conn.execute(query, params)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def init_db():

    conn = db()

    try:

        conn.executescript("""
        CREATE TABLE IF NOT EXISTS guests(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            party_size INTEGER NOT NULL,
            destination TEXT,
            transport TEXT NOT NULL,
            departure TEXT,
            driver_needed INTEGER DEFAULT 0,
            notes TEXT,
            created_at TEXT NOT NULL,
            arrival_confirmed INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS drivers(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            vehicle TEXT,
            destination TEXT,
            available INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS assignments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guest_id INTEGER NOT NULL,
            driver_id INTEGER NOT NULL,
            status TEXT DEFAULT 'Proposed',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS alerts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guest_name TEXT NOT NULL,
            phone TEXT,
            emergency_type TEXT NOT NULL,
            location TEXT,
            details TEXT,
            status TEXT DEFAULT 'Open',
            created_at TEXT NOT NULL
        );
        """)

        existing_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(guests)")
        }

        new_columns = {
            "alcoholic_count": "INTEGER DEFAULT 0",
            "non_alcoholic_count": "INTEGER DEFAULT 0",
            "transport_opt_in": "INTEGER DEFAULT 0",
            "transport_passengers": "INTEGER DEFAULT 0",
            "transport_charge": "INTEGER DEFAULT 0",
            "booking_amount": "INTEGER DEFAULT 0"
        }

        for column, definition in new_columns.items():

            if column not in existing_columns:

                conn.execute(
                    f"ALTER TABLE guests ADD COLUMN {column} {definition}"
                )

        conn.execute("""
            UPDATE guests
            SET
                transport_opt_in = 0,
                transport_passengers = 0,
                transport_charge = 0,
                booking_amount = 0
            WHERE transport_opt_in IS NULL
        """)

        conn.commit()

    finally:
        conn.close()


init_db()


# ==================================================
# 5. HEADER
# ==================================================

st.title("🛡️ SafeCelebration AI")

st.caption(
    "Event Safety • Smart Transport • Guest Wellbeing"
)

st.info(
    "A demonstration coordination platform for hotels and event organisers. "
    "It supports organiser follow-up; it does not dispatch emergency services "
    "or guarantee driver availability."
)


# ==================================================
# 6. SIDEBAR
# ==================================================

with st.sidebar:

    st.header("Event control")

    event_name = st.text_input(
        "Event / venue name",
        "New Year's Eve Celebration"
    )

    st.caption(
        "Demo mode · Records are stored in the application database."
    )

    page = st.radio(
        "Navigate",
        [
            "Overview",
            "Guest registration",
            "Driver management",
            "Transport allocation",
            "SOS assistance",
            "Safe arrival"
        ]
    )


# ==================================================
# 7. OVERVIEW
# ==================================================

if page == "Overview":

    guests = rows(
        "SELECT * FROM guests ORDER BY id DESC"
    )

    drivers = rows(
        "SELECT * FROM drivers"
    )

    alerts = rows("""
        SELECT * FROM alerts
        WHERE status != 'Resolved'
        ORDER BY id DESC
    """)

    total_bookings = len(guests)

    total_people = sum(
        int(g["party_size"] or 0) for g in guests
    )

    transport_requests = sum(
        int(g["transport_opt_in"] or 0) for g in guests
    )

    transport_people = sum(
        int(g["transport_passengers"] or 0) for g in guests
    )

    transport_revenue = sum(
        int(g["transport_charge"] or 0) for g in guests
    )

    available_drivers = sum(
        int(d["available"] or 0) for d in drivers
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Registered bookings", total_bookings)
    c2.metric("Total guests", total_people)
    c3.metric("Transport requests", transport_requests)
    c4.metric("Open SOS alerts", len(alerts))

    st.subheader(
        f"{event_name} · Operations overview"
    )

    a, b, c = st.columns(3)

    a.metric("Transport passengers", transport_people)
    b.metric(
        "Transport revenue",
        f"₹{transport_revenue:,}"
    )
    c.metric("Available drivers", available_drivers)

    st.markdown("### Latest guest registrations")

    if guests:

        st.dataframe(
            pd.DataFrame(guests)[[
                "name",
                "party_size",
                "transport_opt_in",
                "transport_passengers",
                "transport_charge",
                "destination",
                "departure"
            ]],
            width="stretch",
            hide_index=True
        )

    else:

        st.info("No guest registrations yet.")

    st.markdown("### Priority SOS alerts")

    if alerts:

        st.dataframe(
            pd.DataFrame(alerts)[[
                "guest_name",
                "emergency_type",
                "location",
                "status",
                "created_at"
            ]],
            width="stretch",
            hide_index=True
        )

    else:

        st.info("No open SOS alerts.")

    pending = [
        g for g in guests
        if not g["arrival_confirmed"] and g["departure"]
    ]

    st.markdown("### Journey follow-up")

    st.write(
        f"{len(pending)} journey(s) are awaiting arrival confirmation."
    )

    st.caption(
        "Transport revenue is a calculated booking value, "
        "not proof of payment."
    )


# ==================================================
# 8. GUEST REGISTRATION
# ==================================================

elif page == "Guest registration":

    st.subheader("New Year Party Guest Registration")

    # STEP 1: PARTY SIZE

    st.markdown(
        "### 1. How many people are attending?"
    )

    party = st.number_input(
        "Total number of people in this booking (including you)",
        min_value=1,
        max_value=30,
        value=1,
        step=1,
        key="registration_party"
    )

    # STEP 2: BEVERAGE PREFERENCES

    st.markdown("### 2. Beverage preferences")

    st.caption(
        "Please tell us how many guests prefer each type of beverage."
    )

    alcoholic_count = st.number_input(
        "Guests preferring alcoholic beverages",
        min_value=0,
        max_value=30,
        value=0,
        step=1,
        key="registration_alcoholic"
    )

    non_alcoholic_count = st.number_input(
        "Guests preferring non-alcoholic beverages",
        min_value=0,
        max_value=30,
        value=int(party),
        step=1,
        key="registration_non_alcoholic"
    )

    if alcoholic_count + non_alcoholic_count == party:

        st.success(
            "Beverage preference count matches party size."
        )

    else:

        st.warning(
            f"Please allocate all {int(party)} guests. "
            f"Currently allocated: "
            f"{int(alcoholic_count + non_alcoholic_count)}."
        )

    # STEP 3: OPTIONAL HOTEL TRANSPORT

    st.markdown("### 3. Safe journey home")

    st.write(
        "We also provide an optional hotel transport facility "
        "to help guests reach home safely after the celebration."
    )

    st.info(
        f"Hotel transport charge: ₹{TRANSPORT_RATE:,} "
        "per passenger. This is optional and is not an event registration fee."
    )

    wants_transport = st.radio(
        "Would you like to avail of our hotel transport facility?",
        ["Yes", "No"],
        horizontal=True,
        key="registration_transport_choice"
    )

    transport_passengers = 0
    transport_charge = 0

    # STEP 4: TRANSPORT DETAILS ONLY IF YES

    if wants_transport == "Yes":

        st.success(
            "Great! Let's arrange your safe journey home."
        )

        transport_passengers = st.number_input(
            "How many people require hotel transport?",
            min_value=1,
            max_value=30,
            value=1,
            step=1,
            key="registration_transport_passengers"
        )

        transport_charge = (
            int(transport_passengers) * TRANSPORT_RATE
        )

        st.markdown("#### Transport arrangements")

        destination = st.text_input(
            "Destination / drop-off location *",
            key="registration_destination"
        )

        departure = st.text_input(
            "Expected departure time from hotel *",
            placeholder="Example: 01:30 AM",
            key="registration_departure"
        )

        transport_mode = st.selectbox(
            "What type of transport assistance do you need?",
            [
                "Hotel-arranged cab",
                "Hotel pickup / drop",
                "Designated driver for my own car"
            ],
            key="registration_transport_mode"
        )

        driver_needed = (
            transport_mode == "Designated driver for my own car"
        )

        transport_notes = st.text_area(
            "Additional transport requirements",
            key="registration_transport_notes"
        )

        st.info(
            f"Transport charge: {int(transport_passengers)} "
            f"passenger(s) × ₹{TRANSPORT_RATE:,} "
            f"= ₹{transport_charge:,}"
        )

    else:

        destination = ""
        departure = ""
        transport_mode = "No hotel transport"
        driver_needed = False
        transport_notes = ""

        st.info(
            "No hotel transport selected. "
            "All transport questions are skipped. "
            "Transport charge: ₹0."
        )

    # STEP 5: GUEST CONTACT DETAILS

    st.markdown("### 4. Guest contact details")

    with st.form("guest_form", clear_on_submit=True):

        name = st.text_input(
            "Guest full name *"
        )

        phone = st.text_input(
            "Indian mobile number *",
            placeholder="Enter 10-digit mobile number"
        )

        submitted = st.form_submit_button(
            "Register guest",
            type="primary"
        )

    # STEP 6: VALIDATION AND SAVE

    if submitted:

        if not name.strip():

            st.error(
                "Please enter the guest's full name."
            )

        elif not valid_indian_mobile(phone):

            st.error(
                "Invalid mobile number. Enter exactly 10 digits "
                "starting with 6, 7, 8 or 9."
            )

        elif alcoholic_count + non_alcoholic_count != party:

            st.error(
                "Alcoholic and non-alcoholic beverage counts "
                "must add up to the total party size."
            )

        elif (
            wants_transport == "Yes"
            and transport_passengers > party
        ):

            st.error(
                "Transport passenger count cannot exceed "
                "the total party size."
            )

        elif (
            wants_transport == "Yes"
            and not destination.strip()
        ):

            st.error(
                "Please enter the transport destination."
            )

        elif (
            wants_transport == "Yes"
            and not departure.strip()
        ):

            st.error(
                "Please enter the expected departure time."
            )

        else:

            transport_flag = (
                1 if wants_transport == "Yes" else 0
            )

            saved_transport_passengers = (
                int(transport_passengers)
                if transport_flag == 1 else 0
            )

            saved_transport_charge = (
                saved_transport_passengers * TRANSPORT_RATE
                if transport_flag == 1 else 0
            )

            execute("""
                INSERT INTO guests(
                    name,
                    phone,
                    party_size,
                    destination,
                    transport,
                    departure,
                    driver_needed,
                    notes,
                    created_at,
                    alcoholic_count,
                    non_alcoholic_count,
                    transport_opt_in,
                    transport_passengers,
                    transport_charge,
                    booking_amount
                )
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                name.strip(),
                phone.strip(),
                int(party),
                destination.strip(),
                transport_mode,
                departure.strip(),
                int(driver_needed),
                transport_notes.strip(),
                datetime.now().isoformat(timespec="minutes"),
                int(alcoholic_count),
                int(non_alcoholic_count),
                transport_flag,
                saved_transport_passengers,
                saved_transport_charge,
                saved_transport_charge
            ))

            st.success(
                "Guest registration completed successfully!"
            )

            st.markdown("### Booking confirmation")

            st.write(f"Guest name: {name.strip()}")
            st.write(f"Total people: {int(party)}")

            st.write(
                f"Alcoholic beverage preference: "
                f"{int(alcoholic_count)}"
            )

            st.write(
                f"Non-alcoholic beverage preference: "
                f"{int(non_alcoholic_count)}"
            )

            st.write(
                f"Hotel transport: {wants_transport}"
            )

            if transport_flag == 1:

                st.write(
                    f"Transport passengers: "
                    f"{saved_transport_passengers}"
                )

                st.write(
                    f"Destination: {destination.strip()}"
                )

                st.write(
                    f"Departure time: {departure.strip()}"
                )

                st.write(
                    f"Transport preference: {transport_mode}"
                )

                st.write(
                    f"Transport charge: "
                    f"₹{saved_transport_charge:,}"
                )

            else:

                st.write("Transport passengers: 0")
                st.write("Transport charge: ₹0")

            st.caption(
                "Transport charges are calculated based on "
                "the number of passengers requesting hotel transport. "
                "This is not proof of payment."
            )

    # STEP 7: REGISTRATION REGISTER

    st.markdown("### Guest registration register")

    data = rows("""
        SELECT
            id,
            name,
            phone,
            party_size,
            alcoholic_count,
            non_alcoholic_count,
            transport_opt_in,
            transport_passengers,
            transport,
            destination,
            departure,
            transport_charge,
            driver_needed,
            arrival_confirmed
        FROM guests
        ORDER BY id DESC
    """)

    if data:

        display_data = pd.DataFrame(data)

        display_data["Hotel transport"] = (
            display_data["transport_opt_in"]
            .map({1: "Yes", 0: "No"})
        )

        st.dataframe(
            display_data.drop(
                columns=["transport_opt_in"]
            ),
            width="stretch",
            hide_index=True
        )

    else:

        st.info(
            "No guest registrations yet."
        )


# ==================================================
# 9. DRIVER MANAGEMENT
# ==================================================

elif page == "Driver management":

    st.subheader("Driver availability")

    with st.form("driver_form", clear_on_submit=True):

        name = st.text_input("Driver name *")

        phone = st.text_input(
            "Driver mobile number *",
            placeholder="Enter 10-digit Indian mobile number"
        )

        vehicle = st.text_input(
            "Vehicle / registration"
        )

        destination = st.text_input(
            "Areas or destinations covered"
        )

        add = st.form_submit_button(
            "Add driver",
            type="primary"
        )

    if add:

        if not name.strip():

            st.error("Driver name is required.")

        elif not valid_indian_mobile(phone):

            st.error(
                "Enter a valid 10-digit Indian mobile number "
                "starting with 6, 7, 8 or 9."
            )

        else:

            execute("""
                INSERT INTO drivers(
                    name, phone, vehicle, destination, available
                )
                VALUES(?,?,?,?,1)
            """, (
                name.strip(),
                phone.strip(),
                vehicle.strip(),
                destination.strip()
            ))

            st.success(
                "Driver added successfully."
            )

    drivers = rows(
        "SELECT * FROM drivers ORDER BY name"
    )

    if drivers:

        st.dataframe(
            pd.DataFrame(drivers),
            width="stretch",
            hide_index=True
        )

        driver_options = {
            f'{d["name"]} · {d["vehicle"] or "Vehicle not specified"} '
            f'(ID {d["id"]})': d["id"]
            for d in drivers
        }

        selected = st.selectbox(
            "Update driver availability",
            list(driver_options)
        )

        current = next(
            d for d in drivers
            if d["id"] == driver_options[selected]
        )

        available = st.toggle(
            "Available for assignment",
            value=bool(current["available"])
        )

        if st.button("Save availability"):

            execute(
                "UPDATE drivers SET available=? WHERE id=?",
                (int(available), current["id"])
            )

            st.success(
                "Driver availability updated."
            )

    else:

        st.info("No drivers added yet.")


# ==================================================
# 10. TRANSPORT ALLOCATION
# ==================================================

elif page == "Transport allocation":

    st.subheader("Driver matching")

    requests = rows("""
        SELECT * FROM guests
        WHERE driver_needed=1
        ORDER BY id DESC
    """)

    drivers = rows("""
        SELECT * FROM drivers
        WHERE available=1
        ORDER BY name
    """)

    if not requests:

        st.info(
            "No guests have requested a designated driver for their own car."
        )

    else:

        guest_map = {
            f'{g["name"]} · {g["destination"] or "Destination not provided"} '
            f'· {g["departure"] or "Time not provided"} '
            f'(Guest {g["id"]})': g
            for g in requests
        }

        chosen_guest_label = st.selectbox(
            "Select guest request",
            list(guest_map)
        )

        guest = guest_map[chosen_guest_label]

        if drivers:

            def score(d):

                dest = (
                    guest["destination"] or ""
                ).lower()

                coverage = (
                    d["destination"] or ""
                ).lower()

                if dest and coverage and (
                    dest in coverage or coverage in dest
                ):
                    return 2

                if not dest or not coverage:
                    return 1

                return 0

            ranked = sorted(
                drivers,
                key=score,
                reverse=True
            )

            st.markdown(
                "### Suggested available drivers"
            )

            st.caption(
                "Suggestions use destination text matching and availability. "
                "Organiser confirmation is required before an assignment."
            )

            for d in ranked:

                st.write(
                    f'**{d["name"]}** · '
                    f'{d["vehicle"] or "Vehicle not specified"} · '
                    f'Coverage: {d["destination"] or "Not specified"}'
                )

            driver_map = {
                f'{d["name"]} · {d["vehicle"] or "Vehicle not specified"} '
                f'(ID {d["id"]})': d
                for d in ranked
            }

            choice = st.selectbox(
                "Choose driver to propose",
                list(driver_map)
            )

            if st.button(
                "Create driver assignment",
                type="primary"
            ):

                d = driver_map[choice]

                execute("""
                    INSERT INTO assignments(
                        guest_id,
                        driver_id,
                        status,
                        created_at
                    )
                    VALUES(?,?,?,?)
                """, (
                    guest["id"],
                    d["id"],
                    "Proposed",
                    datetime.now().isoformat(timespec="minutes")
                ))

                st.success(
                    "Driver assignment proposal created. "
                    "Organiser must confirm with the driver and guest."
                )

        else:

            st.warning(
                "No available drivers. Add drivers first."
            )

    st.markdown("### Assignment register")

    ass = rows("""
        SELECT
            a.id,
            g.name AS guest,
            d.name AS driver,
            a.status,
            a.created_at
        FROM assignments a
        JOIN guests g ON g.id=a.guest_id
        JOIN drivers d ON d.id=a.driver_id
        ORDER BY a.id DESC
    """)

    if ass:

        st.dataframe(
            pd.DataFrame(ass),
            width="stretch",
            hide_index=True
        )

        ids = {
            f'Assignment {a["id"]} · {a["guest"]} → {a["driver"]}': a["id"]
            for a in ass
        }

        selected = st.selectbox(
            "Update assignment status",
            list(ids)
        )

        status = st.selectbox(
            "Status",
            [
                "Proposed",
                "Confirmed",
                "Completed",
                "Cancelled"
            ]
        )

        if st.button("Update assignment"):

            execute(
                "UPDATE assignments SET status=? WHERE id=?",
                (status, ids[selected])
            )

            st.success(
                "Assignment status updated."
            )


# ==================================================
# 11. SOS ASSISTANCE
# ==================================================

elif page == "SOS assistance":

    st.subheader("Emergency assistance request")

    st.warning(
        "For immediate danger or a medical emergency, contact local "
        "emergency services directly. This form only alerts the event "
        "organiser and is not an emergency dispatch service."
    )

    with st.form("sos_form", clear_on_submit=True):

        guest_name = st.text_input(
            "Guest name *"
        )

        phone = st.text_input(
            "Contact number",
            placeholder="10-digit Indian mobile number"
        )

        emergency = st.selectbox(
            "Type of assistance",
            [
                "Medical assistance",
                "Unsafe / stranded guest",
                "Transport emergency",
                "Lost / separated person",
                "Security concern",
                "Other"
            ]
        )

        location = st.text_input(
            "Current location / venue area"
        )

        details = st.text_area(
            "Brief details"
        )

        submit_sos = st.form_submit_button(
            "Raise SOS alert",
            type="primary"
        )

    if submit_sos:

        if not guest_name.strip():

            st.error(
                "Please enter the guest name."
            )

        elif phone.strip() and not valid_indian_mobile(phone):

            st.error(
                "Enter a valid 10-digit Indian mobile number."
            )

        else:

            execute("""
                INSERT INTO alerts(
                    guest_name,
                    phone,
                    emergency_type,
                    location,
                    details,
                    status,
                    created_at
                )
                VALUES(?,?,?,?,?,?,?)
            """, (
                guest_name.strip(),
                phone.strip(),
                emergency,
                location.strip(),
                details.strip(),
                "Open",
                datetime.now().isoformat(timespec="minutes")
            ))

            st.error(
                "SOS alert recorded for organiser attention."
            )

    alerts = rows(
        "SELECT * FROM alerts ORDER BY id DESC"
    )

    st.markdown("### SOS alert register")

    if alerts:

        st.dataframe(
            pd.DataFrame(alerts),
            width="stretch",
            hide_index=True
        )

        alert_map = {
            f'Alert {a["id"]} · {a["guest_name"]} · '
            f'{a["emergency_type"]}': a["id"]
            for a in alerts
        }

        selected = st.selectbox(
            "Select alert to update",
            list(alert_map)
        )

        status = st.selectbox(
            "Alert status",
            [
                "Open",
                "Acknowledged",
                "In progress",
                "Resolved"
            ]
        )

        if st.button("Update SOS status"):

            execute(
                "UPDATE alerts SET status=? WHERE id=?",
                (status, alert_map[selected])
            )

            st.success(
                "SOS status updated."
            )

    else:

        st.info(
            "No SOS alerts recorded yet."
        )


# ==================================================
# 12. SAFE ARRIVAL
# ==================================================

elif page == "Safe arrival":

    st.subheader("Safe arrival confirmation")

    guests = rows(
        "SELECT * FROM guests ORDER BY id DESC"
    )

    if not guests:

        st.info(
            "No guests are registered yet."
        )

    else:

        guest_map = {
            f'{g["name"]} · {g["phone"]} · Guest {g["id"]}': g
            for g in guests
        }

        chosen = st.selectbox(
            "Select guest",
            list(guest_map)
        )

        guest = guest_map[chosen]

        st.write(
            f'**Destination:** {guest["destination"] or "Not provided"}'
        )

        st.write(
            f'**Expected departure:** '
            f'{guest["departure"] or "Not provided"}'
        )

        st.write(
            f'**Arrival status:** '
            f'{"Confirmed" if guest["arrival_confirmed"] else "Awaiting confirmation"}'
        )

        if (
            not guest["arrival_confirmed"]
            and st.button(
                "Confirm safe arrival",
                type="primary"
            )
        ):

            execute(
                "UPDATE guests SET arrival_confirmed=1 WHERE id=?",
                (guest["id"],)
            )

            st.success(
                "Safe arrival recorded."
            )

        elif guest["arrival_confirmed"]:

            st.success(
                "This guest's safe arrival has already been confirmed."
            )

    st.markdown(
        "### Journeys awaiting confirmation"
    )

    pending = [
        g for g in guests
        if not g["arrival_confirmed"] and g["departure"]
    ]

    if pending:

        st.dataframe(
            pd.DataFrame(pending)[[
                "name",
                "phone",
                "destination",
                "departure",
                "transport"
            ]],
            width="stretch",
            hide_index=True
        )

    else:

        st.info(
            "No pending journeys."
        )


# ==================================================
# 13. FOOTER
# ==================================================

st.divider()

st.caption(
    "SafeCelebration AI · Event organiser coordination prototype · "
    "Transport availability and payment must be confirmed by the organiser. "
    "Use established emergency services for real incidents."
)
