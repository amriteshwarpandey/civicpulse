# Decisions

## CLIP with sentences instead of a trained detector

A trained detector needs thousands of labelled street photos, and a new one for every new kind of fault. Sentences need none, and a new kind of fault is a few lines in `categories.py`. The same vector also measures how alike two photos are. The cost is accuracy on hard photos, so unsure results go to a person.

## The photo is accepted first and understood later

The upload answers as soon as the photo is stored. Recognition runs in a worker, because it takes up to a second and a storm brings many reports at once. The job can run twice without filing a report twice.

## PostGIS, with a fallback

Nearby faults are found with a spatial index in PostgreSQL. On SQLite the same query uses a bounding box and exact distances in Python. That is slower, but it lets people try the project without a database server.

## Joining is visible and can be wrong

The reasons for joining two reports are stored with the report. A hidden merge that is wrong would make a real fault disappear.
