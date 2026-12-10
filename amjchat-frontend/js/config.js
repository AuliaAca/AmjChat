// Konfigurasi koneksi ke backend (be/). Biarkan apiBase kosong untuk mode demo:
// penilaian dihitung di browser, tanpa server.
//
// PENTING: nilai "paths" di bawah adalah PERKIRAAN. Samakan dengan endpoint di
// http://localhost:8000/docs (main.py) sebelum mengisi apiBase.
window.AMJ_CONFIG = {
  apiBase: "",            // contoh: "http://localhost:8000"
  poll: 2000,             // interval polling hasil evaluasi (ms)
  paths: {
    submit: "/evaluations",                 // POST multipart: audio + question -> 202 {id}
    status: (id) => "/evaluations/" + id,   // GET -> {status, scores, metrics, transcript}
  },
};
