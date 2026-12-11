// Backend connection (be/). Leave apiBase empty for demo mode: scoring runs in the browser.
//
// IMPORTANT: the "paths" below are GUESSES. Match them to the real routes shown at
// http://localhost:8000/docs (main.py) before filling in apiBase.
window.AMJ_CONFIG = {
  apiBase: "",            // e.g. "http://localhost:8000"
  poll: 2000,             // how often to ask for the result (ms)
  paths: {
    submit: "/evaluations",                 // POST multipart: audio + question -> 202 {id}
    status: (id) => "/evaluations/" + id,   // GET -> {status, scores, metrics, transcript}
  },
};
