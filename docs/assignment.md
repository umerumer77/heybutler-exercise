# Roomline

[Live demo](https://heybutler-exercise.vercel.app/) · [Source code](https://github.com/umerumer77/heybutler-exercise)

## How it works

<div class="guide-flows">
  <section class="guide-flow" aria-labelledby="staff-flow">
    <h3 id="staff-flow">Staff board</h3>
    <ol class="flow-steps">
      <li>
        <div class="flow-node occupied"><strong>Occupied</strong></div>
        <div class="flow-arrow"><span aria-hidden="true">↓</span> Check out guest</div>
      </li>
      <li>
        <div class="flow-node dirty"><strong>Dirty</strong><span>A cleaning task is created. Staff can assign a cleaner.</span></div>
        <div class="flow-arrow"><span aria-hidden="true">↓</span> Mark cleaned</div>
      </li>
      <li><div class="flow-node ready"><strong>Ready</strong><span>Check in the next guest to return to Occupied.</span></div></li>
    </ol>
  </section>
  <section class="guide-flow" aria-labelledby="guest-flow">
    <h3 id="guest-flow">Guest view</h3>
    <ol class="flow-steps">
      <li>
        <div class="flow-node"><strong>Choose an occupied room</strong><span>Write a request in your own words.</span></div>
        <div class="flow-arrow" aria-hidden="true">↓</div>
      </li>
      <li>
        <div class="flow-node"><strong>Gemini interprets the message</strong><span>Roomline checks the result.</span></div>
        <ul class="flow-outcomes">
          <li class="flow-node ready"><strong>Task or note</strong><span>A clear housekeeping request appears in the room.</span></li>
          <li class="flow-node dirty"><strong>Needs review</strong><span>Staff see the original message if it needs a decision or AI processing fails.</span></li>
        </ul>
      </li>
    </ol>
  </section>
</div>

Use **Copy board link** to share the same rooms, tasks and requests across browsers. **Guest view** uses the board you opened it from.

## Design and tech choices

I called it **Roomline** because every task and guest request connects to a room. Blue, amber and green mark **Occupied**, **Dirty** and **Ready** alongside text and icons. On mobile, the bottom navigation keeps the staff board and review queue within reach.

I chose **Vue 3**, **Python with FastAPI**, and **Firestore** because Butler AI uses them. **TypeScript** describes the data the frontend expects, **Vite** builds it, and **Pydantic** validates API inputs and Gemini’s output. Firestore saves room changes and their cleaning tasks together. **SQLite** supports local development, and **Vercel** gives reviewers one public URL.

## How I used AI

I brainstormed the staff and guest workflows with Codex before building. Implementation took about 2.5 hours, with Codex helping with coding and tests.

Roomline uses `gemini-3.5-flash-lite` by default. Gemini includes a quote from the guest’s message with each item. The backend verifies the quote and confirms the stay is still active. The key stays on the server. If a key is invalid or expired, Roomline can try a backup. Quota and processing failures go to **Needs review**.

## Booking updates, tests and next steps

Rooms with an arrival today appear first in each status group. The API uses event IDs to catch repeats and occurrence times to keep a late checkout from undoing a newer check-in. Tests cover those cases, the room transitions, and Gemini’s review fallback. The [README](https://github.com/umerumer77/heybutler-exercise/blob/main/README.md) has sample events and test commands.

The demo uses fictional rooms. For a live hotel, I’d add staff sign-in, verified guest stay links, and authenticated booking updates from the hotel’s system.
