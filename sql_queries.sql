-- 1 Flights per aircraft model
SELECT a.model, COUNT(*) AS total_flights
FROM aircraft a
JOIN flights f
ON a.registration = f.aircraft_registration
GROUP BY a.model
ORDER BY total_flights DESC;

-- 2 Aircraft assigned to more than 5 flights
SELECT a.registration, a.model, COUNT(*) AS flight_count
FROM aircraft a
JOIN flights f
ON a.registration = f.aircraft_registration
GROUP BY a.registration, a.model
HAVING COUNT(*) > 5;

-- 3 Airports with more than 5 outbound flights
SELECT ap.name, COUNT(*) AS outbound_flights
FROM airport ap
JOIN flights f
ON ap.iata = f.origin_iata
GROUP BY ap.name
HAVING COUNT(*) > 5;

-- 4 Top 3 destination airports
SELECT ap.name, ap.city, COUNT(*) AS arrivals
FROM airport ap
JOIN flights f
ON ap.iata = f.destination_iata
GROUP BY ap.name, ap.city
ORDER BY arrivals DESC
LIMIT 3;

-- 5 Domestic vs International flights
SELECT f.flight_number,
f.origin_iata,
f.destination_iata,
CASE
WHEN o.country = d.country THEN 'Domestic'
ELSE 'International'
END AS flight_type
FROM flights f
JOIN airport o ON f.origin_iata=o.iata
JOIN airport d ON f.destination_iata=d.iata;

-- 6 Latest arrivals at DEL
SELECT f.flight_number,
f.aircraft_registration,
o.name AS origin_airport,
f.actual_arrival
FROM flights f
JOIN airport o
ON f.origin_iata=o.iata
WHERE f.destination_iata='DEL'
ORDER BY f.actual_arrival DESC
LIMIT 5;

-- 7 Airports with no arriving flights
SELECT name
FROM airport
WHERE iata NOT IN
(SELECT DISTINCT destination_iata FROM flights);

-- 8 Airline status counts
SELECT airline_code,
SUM(CASE WHEN status='On Time' THEN 1 ELSE 0 END) AS ontime,
SUM(CASE WHEN status='Delayed' THEN 1 ELSE 0 END) AS delayed,
SUM(CASE WHEN status='Cancelled' THEN 1 ELSE 0 END) AS cancelled
FROM flights
GROUP BY airline_code;

-- 9 Cancelled flights
SELECT f.flight_number,
f.aircraft_registration,
o.name AS origin,
d.name AS destination
FROM flights f
JOIN airport o ON f.origin_iata=o.iata
JOIN airport d ON f.destination_iata=d.iata
WHERE f.status='Cancelled';

-- 10 City pairs with more than 2 aircraft models
SELECT origin_iata,
destination_iata,
COUNT(DISTINCT aircraft_registration)
FROM flights
GROUP BY origin_iata,destination_iata
HAVING COUNT(DISTINCT aircraft_registration)>2;

-- 11 Delay percentage by airport
SELECT destination_iata,
ROUND(
100.0*SUM(CASE WHEN status='Delayed' THEN 1 ELSE 0 END)
/COUNT(*),2
) AS delay_percentage
FROM flights
GROUP BY destination_iata
ORDER BY delay_percentage DESC;