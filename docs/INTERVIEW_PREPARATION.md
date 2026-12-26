# Resume and interview preparation

Read the code before you use this. If you cannot explain a line below in your own words, look at
the file that is named next to it.

## Resume entry

**CivicTrack: Smart City Complaint Intelligence Platform** | React, TypeScript, FastAPI, PostgreSQL (pgvector), MQTT, ESP32 (MicroPython), Redis, scikit-learn, ONNX Runtime, Docker

- Built a full-stack complaint platform with 3 roles, department-based authorization and deadline escalation, covered by 62 backend, 11 frontend and 6 browser tests.
- Added an IoT pipeline (ESP32 with MicroPython, MQTT, signed messages) that opens complaints for full bins or high water and confirms the repair, with protection against wrong and repeated messages.
- Built a text classifier on transformer sentence embeddings (MiniLM, ONNX Runtime) that reaches 89% accuracy and 99% top-3 accuracy over 13 categories on 104 unseen sentences, compared with 73% for TF-IDF.
- Predicted 7-day resolution from 57,000+ real NYC 311 complaints with a time-based split (ROC AUC 0.795) and added semantic search with pgvector that finds 78% of duplicate reports written in other words without a false alarm on 40 test pairs.

## 60-second explanation

"CivicTrack lets citizens report problems like potholes or water leaks. The user describes the
problem, and a text model suggests the category, which decides the department. At the same time we
look for similar open complaints within 250 metres, so people support an existing report instead of
making a copy. Officers work on their department's list, every category has a deadline, and a
background job escalates overdue complaints. The complaint is closed only when the citizen agrees.
The backend is FastAPI with PostgreSQL, the frontend is React with TypeScript. The most interesting
part was the model: it had 0.97 in cross-validation but only 52% on normal sentences, because the
training data used official words. I fixed the data and the evaluation, and later replaced counting words by
a small transformer that understands meaning. Now it is 89%, and the same vectors in PostgreSQL find
duplicates and show officers how a similar problem was solved before. City sensors send signed values over
MQTT: a full bin opens its own complaint, and after the repair the sensor confirms it."

## Architecture in short

Browser, then FastAPI route (checks input and role), then service (business rule), then database.
Models are files loaded once into memory. Access tokens live 15 minutes in memory, refresh tokens
are in an HttpOnly cookie and only their hash is in the database.

## 20 questions and answers

1. **Why FastAPI?** The models are in Python, so one language is enough. It also checks input from type hints and creates the API documentation.
2. **Why PostgreSQL and not MongoDB?** Users, departments, categories and complaints are strongly related. Foreign keys and constraints protect the data, and medians are one SQL function (`percentile_cont`).
3. **How does login work?** The password is checked with Argon2. The server returns a 15-minute JWT and sets a refresh token cookie. When the JWT expires, the frontend gets a new one and repeats the request (`frontend/src/lib/api.ts`).
4. **Why not store the token in localStorage?** Any script on the page can read localStorage. An HttpOnly cookie cannot be read by JavaScript.
5. **Can a refresh token be used twice?** Only for 30 seconds. Each use returns a new token and the old one ends 30 seconds later. Without this time, a fast double reload signed the user out, because the page was gone before the new cookie arrived.
6. **How do you stop an officer from changing another department's complaint?** `can_manage` in `services/complaints.py` compares the departments on the server. Hiding a button is not security.
7. **How do you prevent SQL injection?** SQLAlchemy sends values separately from the SQL text. The search also escapes `%` and `_`.
8. **How are duplicates found?** First the index removes far rows, then the haversine distance keeps those within 250 m, then pgvector compares the meaning (cosine similarity of the embeddings, at least 0.45). The limit was chosen on 40 pairs and tested on 40 others.
9. **What is a sentence embedding?** 384 numbers that a transformer calculates from a text. Texts with a similar meaning get similar numbers, even without a common word. MiniLM was trained by others; I use it unchanged and train only the logistic regression on top (`app/ml/sentences.py`).
10. **Why not TF-IDF?** It counts words, so "rats" and "rodent" are unrelated. In validation TF-IDF reached macro F1 0.54, the embeddings 0.84. TF-IDF stays in the training script as the simple method to beat.
11. **Why was 0.97 misleading?** Training and validation used the same official style. Real users write differently. That is called domain shift.
12. **Is your test set trustworthy?** It has only 104 sentences that were written for the project, so the exact number is uncertain (roughly plus or minus 6 points). It was not used for training or for choosing the model.
13. **Why a time-based split for the second model?** In real use we predict the future from the past. A random split would mix them and look too good.
14. **Why leave out complaints after 24 October?** The data ends on 31 October. A complaint from the 30th has not had 7 days yet, so its label is unknown.
15. **How does DBSCAN work and why not k-means?** It joins points that have at least 6 neighbours within 200 m. It does not need the number of clusters and it ignores single points as noise.
16. **What if two people support a complaint at the same moment?** The row is locked, so both are counted. The table's primary key (complaint, user) stops one person from counting twice.
17. **What happens if two servers run the deadline job?** `UPDATE ... WHERE escalated = false RETURNING id` gives each complaint to only one of them.
18. **What do you do with uploaded photos?** Limit the size, open them with Pillow, make them smaller and save again as JPEG. That proves it is an image and removes GPS data.
19. **Which indexes did you add?** (status, due_at) for overdue lists, (category, created_at) for filters, created_at for the newest list, (latitude, longitude) for nearby search, and an HNSW index on the embedding, which finds similar vectors without comparing all rows.
20. **How would you scale it?** More API containers behind a load balancer (state is in PostgreSQL and Redis), photos in object storage, PostGIS for geo queries, and a separate worker for the job.

## Questions about the sensors

- **Why MQTT and not HTTP?** The messages are small, the connection stays open, and the broker keeps messages while the server restarts (QoS 1 and a fixed client name).
- **How do you know that a message is real?** Every sensor has its own key. It signs the text with HMAC-SHA256, and the server calculates the same signature. The number `n` must grow, so a recorded message cannot be sent again.
- **Where is the key stored?** Nowhere: it is calculated from the server secret, the sensor id and a version. A new version makes the old key useless.
- **Why three readings in a row?** One wrong echo must not open a complaint. Between the limit (85 %) and normal (50 %) nothing changes, so a value near the limit does not jump.
- **Was it tested with hardware?** No. The device code ran in MicroPython on a computer and its messages arrived in the database. The demo sensors are simulated and marked in the app.

## Questions about devices

- **How does the app work on different devices?** One React app with responsive Tailwind classes. Phones get a bar at the bottom, tablets a menu button, laptops a fixed menu. `frontend/e2e/devices.spec.ts` opens every page in five sizes and fails when something is too wide.
- **What makes it installable?** A manifest with name and icons, and a service worker (`frontend/public/sw.js`) that keeps the files of the app. It never saves answers of the API, because they can hold personal data.
- **Why is there a Caddy container?** Browsers give the camera, the sensors and the service worker only to HTTPS or `localhost`. Caddy makes a certificate for the home network and passes the requests to the app.

## Challenges and solutions

| Challenge | Solution |
| --- | --- |
| Duplicates in other words were not found (TF-IDF: AUC 0.56 on 80 pairs) | Compare the meaning with sentence embeddings (AUC 0.94) |
| Users who signed in very fast were signed out again | The page looks for an old session and tried a second time. Its late answer "no session" deleted the new one. Now it is ignored after a login, and a test repeats the case |
| Great validation score, poor on real sentences | Added everyday phrases, changed validation to that kind of text |
| Dashboard returned error 500 only when solved complaints existed | PostgreSQL returned a `Decimal` that JSON cannot store. Fixed, and added a test for it |
| Unknown labels at the end of the data | Used only complaints that had the full 7 days |

## Possible improvements

- Collect corrected categories from officers and retrain (the suggestion is already stored per complaint).
- Email or SMS notifications, more languages, PostGIS, photo classification.
