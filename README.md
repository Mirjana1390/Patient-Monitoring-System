# Patient Monitor

Patient Monitor is a Flask web application for demonstrating how patients can submit health readings and how doctors can review them. It uses Microsoft SQL Server for accounts, monitoring limits, readings, and follow-up messages.

## Features

- Separate doctor and patient registration and sign-in
- Patients can select a registered doctor when creating an account
- Entry and history for blood pressure, blood sugar, temperature, heart rate, and oxygen saturation
- Per-patient measurement limits configured by the assigned doctor
- Red highlighting for flagged readings in both dashboards
- Doctor follow-up messages visible to the patient

## Requirements

- Python
- Microsoft SQL Server Express
- SQL Server Management Studio (SSMS)
- Microsoft ODBC Driver 18 for SQL Server

### Patient Monitoring Module
![Roles](roles.png)
<br><br>

![alt text](image.png)
<br><br>

![alt text](image-1.png)

## How patients are assigned to a doctor

A doctor must register before patients can be assigned to them. There are two ways to add a patient:

1. **Doctor adds the patient.** The doctor signs in and uses **Add a patient** on the dashboard. The app creates the patient's account and assigns it to that doctor.

2. **Patient registers independently.** The patient selects a registered doctor from the dropdown during sign-up. After registration, the patient automatically appears under **Assigned patients** on that doctor's dashboard.

Once the patient is assigned, the doctor can configure measurement limits, review flagged readings, and send follow-up messages.<br>

![alt text](image-2.png)
<br><br>


![alt text](image-3.png)<br>
<br>

![alt text](image-4.png)

## Run locally

1. Open `sql_server_setup.sql` in SSMS and execute it to create the `patient_monitor` database and tables.
2. Open the project folder in VS Code and run:

   ```powershell
   python -m pip install -r requirements.txt
   python app.py
   ```

3. Open [http://127.0.0.1:8765](http://127.0.0.1:8765).

The app uses Windows Authentication and expects `localhost\SQLEXPRESS`. If your SQL Server instance has a different name, update the server in `app.py`.

## Try the demo workflow

1. Register a demo doctor. Then register a demo patient and select that doctor.
2. Sign in as the doctor and set lower and upper limits for one measurement.
3. Sign in as the patient and submit a fictional reading outside those limits.
4. Check the red **Pending review** row in the patient's measurement history.
5. Sign back in as the doctor, open the alert, and send a follow-up. The patient can see the **Reviewed** status and message after signing back in.

Use fictional accounts and readings for the demo.