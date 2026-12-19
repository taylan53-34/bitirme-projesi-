# AcademicTracker — Course Attendance & Weighted Grade Target System

Graduation Project   

A lightweight, offline local web application (~0 TL direct cost) built with Python's standard library and SQLite (`tracker.db`). No external packages or cloud services are required.

## Current Prototype Features
- Dashboard showing course attendance margins (`SAFE`, `WARNING` ≥75%, `EXCEEDED`)
- Attendance logging (`Absent`, `Late`, `Excused`, `Present`) with delete support
- Weighted assessment management with 100% weight-sum validation
- Target grade solver (`ATTAINABLE`, `SECURED`, `UNATTAINABLE`) and live client-side What-If simulator
- Course creation/deletion, demo data reset, CSV summary export, and JSON backup

## How to Run
```bash
python3 app.py
On Windows, use python app.py.
