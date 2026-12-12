# Roomline · Butler AI engineering exercise

[Live demo](https://heybutler-exercise.vercel.app/) · [Source code](https://github.com/umerumer77/heybutler-exercise)

I used Codex to brainstorm how guests and hotel staff would use Roomline. Once I understood how guest requests reach staff and how rooms move from checkout to ready, I started building. I spent about 2.5 hours on implementation and used Codex to help with coding and testing.

I called it **Roomline** because the room connects the work. Staff can see what the current guest needs, track cleaning after checkout, and know when the room is ready again.

## Try the demo

1. Open **Guest view**, choose an occupied room, and send “Please bring two fresh towels and clean after 2 pm.” The room shows the housekeeping items, including the quantity and timing.
2. Send “Could you book breakfast for me?” **Needs review** shows the original message. Staff can add a task or note, or close the request after handling it. When assigning a task, each cleaner’s option shows their open workload. **View pending tasks** lists the rooms and work behind that count.
3. On the staff board, open an **Occupied** room and select **Check out guest**. It moves to **Dirty** and gets a cleaning task. Assign a cleaner and select **Mark cleaned** to move it to **Ready**. From a Ready room, use **Check in guest** to start a new stay.

**Copy board link** opens the same demo board in another browser. The guest link also uses that board, so staff see requests from the correct demo rooms.

## Labels, colours and layout

I used **Occupied**, **Dirty** and **Ready** because each label tells staff what they can do next. **Needs review** marks messages that need a staff decision. The warm neutral background keeps attention on the board, with muted blue for Occupied, amber for Dirty and green for Ready. Icons and text reinforce the colours. On mobile, Housekeeping and Needs review stay within reach in the bottom navigation while the room list scrolls.

## Why this stack

Butler AI’s job description mentions Vue/Nuxt dashboards and Python APIs, and lists FastAPI and Firestore in its core stack. I chose **Vue 3**, **Python with FastAPI** and **Firestore** so the exercise would give me practice with the tools I’d use in the role.

- **Vue 3** powers the staff board and guest form. I added **TypeScript** to make the API data types explicit and chose **Vite** for a simple build for this small app.
- **FastAPI** exposes the room and guest request endpoints. **Pydantic** validates API inputs and Gemini’s structured output.
- **Firestore** stores the hosted demo. A transaction saves a room’s status and its cleaning task together. **SQLite** keeps local development and tests easy to run.
- **Vercel** serves the frontend and API from one public URL, so reviewers can open the demo directly.

## How Gemini fits in

I chose Gemini to interpret natural guest messages and return structured output that the Python backend can validate. The system prompt asks for a **task** for a concrete housekeeping action, a **note** for a preference or restriction, and **review** for unclear or out-of-scope requests. Each proposed item includes an exact quote from the guest’s message. Python checks that quote, validates the output and confirms the stay is still active before saving room items.

The default model is `gemini-3.5-flash-lite`. The primary key is configured on the server as `GEMINI_API_KEY_1`, with up to three optional backup slots. Roomline tries a backup when Gemini rejects a key as invalid or expired. If a quota is reached, Gemini fails, or the response calls for a staff decision, Roomline sends the original message to **Needs review**.

## Messy updates and arrival priority

Booking systems can send a check-in or checkout to the API. Roomline records the event ID to catch repeats and compares the time the event happened with the room’s latest booking update. This keeps a late checkout from undoing a newer check-in. Rooms with an arrival today appear first within their status group, using the hotel’s local date.

## Tests and trade-offs

The tests cover room transitions, cleaner assignment, duplicate and late booking events, and what happens when Gemini succeeds, fails or reaches its quota. The [README](https://github.com/umerumer77/heybutler-exercise/blob/main/README.md) has the commands and sample booking events.

The demo uses fictional rooms and a shared board link so anyone can try it. For a live hotel, I’d add staff sign-in, verified guest stay links, and authenticated updates from a real property management system.
