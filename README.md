# Air Tracker: Flight Analytics

## Project Overview
Air Tracker is a flight analytics dashboard built using Python, SQL, and Streamlit.  
The system collects aviation data using the AeroDataBox API and stores it in a relational database.  
Users can explore airports, search flights, analyze delays, and visualize aviation trends.

---

## Technologies Used
Python
SQLite Database
Streamlit
Pandas
Plotly
AeroDataBox API

---

## Database Tables

### airport
airport_id
icao_code
iata_code
name
city
country
continent
latitude
longitude
timezone

### aircraft
aircraft_id
registration
model
manufacturer
icao_type_code
owner

### flights
flight_id
flight_number
aircraft_registration
origin_iata
destination_iata
scheduled_departure
actual_departure
actual_arrival
status
airline_code

### airport_delays
delay_id
airport_iata
delay_date
total_flights
delayed_flights
avg_delay_min
median_delay_min
canceled_flights

---

## Features

Dashboard
Search flights
Airport details viewer
Aircraft details viewer
Delay analysis
Route leaderboards
SQL insights

---

## How to Run

Install libraries

pip install -r requirements.txt

Run streamlit app

streamlit run air_tracker.py

---

## Key Insights

Flight delay distribution  
Top busiest routes  
Airline performance analysis  
Airport delay percentage

---

## Author
Priyadharshini R