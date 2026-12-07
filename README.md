# SafeCelebration AI

AI-powered event safety and smart transport coordination prototype for hotels and event organisers.

## Features
- Guest registration and transport preferences
- Driver directory and availability
- Destination-aware driver suggestions (organiser confirms assignments)
- SOS alert register and status tracking
- Safe-arrival confirmation
- Organiser overview dashboard

## Run locally (Windows CMD)
```cmd
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
streamlit run app.py
```

## Deploy to Google Cloud Run
```cmd
gcloud run deploy safecelebration-ai --source . --region asia-south1 --allow-unauthenticated
```

## Safety and limitations
This prototype does not dispatch emergency services, track a guest's live location, verify driver credentials, or guarantee driver availability. For immediate danger or medical emergencies, guests must contact local emergency services. Organisers must verify driver availability, suitability and consent before confirming an assignment.

## Hackathon positioning
Hospitality & Event Operations Management: a reusable coordination layer for New Year's Eve events, weddings, concerts and corporate gatherings.
