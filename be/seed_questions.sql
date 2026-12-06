-- AmjChat - bank soal awal, 30 soal.
-- Jalankan setelah schema.sql.
--
-- level 1-2 : 60 detik  (pertanyaan pribadi dan pengalaman, kalimat sederhana)
-- level 3-5 : 120 detik (opini, hipotetis, argumentatif)
--
-- Soal ditulis sendiri, tidak disalin dari buku persiapan tes, supaya tidak ada
-- masalah lisensi saat proyek dipublikasikan.

INSERT INTO questions (text, category, level, answer_seconds) VALUES

-- ===== Level 1 - perkenalan, kalimat sederhana, present tense =====
('Tell me about your hometown. What is it like to live there?',          'personal',     1,  60),
('What do you usually do on weekends?',                                  'personal',     1,  60),
('Describe your favourite meal and why you like it.',                    'description',  1,  60),
('How do you travel to campus every day?',                               'personal',     1,  60),
('What kind of music do you listen to, and when do you listen to it?',   'personal',     1,  60),
('Tell me about someone in your family you spend a lot of time with.',   'personal',     1,  60),

-- ===== Level 2 - pengalaman, past tense, cerita pendek =====
('Describe a skill you learned recently and how you learned it.',        'experience',   2,  60),
('Talk about a trip you enjoyed. Where did you go and what happened?',   'experience',   2,  60),
('Describe a room where you spend a lot of time.',                       'description',  2,  60),
('Tell me about a teacher who helped you, and what they did.',           'experience',   2,  60),
('What did you do during your last long holiday?',                       'experience',   2,  60),
('Describe an app you open every day and what you use it for.',          'description',  2,  60),

-- ===== Level 3 - opini sederhana dengan alasan =====
('Should university education be free? Explain your reasoning.',         'opinion',      3, 120),
('Is it better to live in a large city or a small town? Why?',           'opinion',      3, 120),
('Describe a problem in your neighbourhood and how you would fix it.',   'description',  3, 120),
('Do you think people read fewer books now than before? Why?',           'opinion',      3, 120),
('What makes someone a good leader? Give examples.',                     'opinion',      3, 120),
('Explain why many students choose to study in another country.',        'opinion',      3, 120),

-- ===== Level 4 - hipotetis, membutuhkan conditional =====
('If you could change one thing about your city, what would it be and why?',        'hypothetical', 4, 120),
('If you had to teach a class tomorrow, what would you teach and how?',             'hypothetical', 4, 120),
('Imagine your phone stopped working for a month. How would your life change?',     'hypothetical', 4, 120),
('If you were given funding for one project, what problem would you solve?',        'hypothetical', 4, 120),
('Suppose most people worked from home permanently. What would happen to cities?',  'hypothetical', 4, 120),
('If you could speak to yourself five years ago, what advice would you give?',      'hypothetical', 4, 120),

-- ===== Level 5 - argumentatif, menuntut struktur dan nuansa =====
('Some people think social media harms real friendships. To what extent do you agree?',           'opinion', 5, 120),
('Technology has made people less patient. Do you agree? Support your view.',                     'opinion', 5, 120),
('Should governments limit how much energy an individual can use? Discuss both sides.',           'opinion', 5, 120),
('Is economic growth always good for a country? Explain your position.',                          'opinion', 5, 120),
('Some argue that artificial intelligence reduces the value of human skill. What is your view?',  'opinion', 5, 120),
('To what extent should schools teach values rather than only knowledge?',                        'opinion', 5, 120);

-- Pemeriksaan cepat setelah seed:
--   SELECT level, category, count(*) FROM questions GROUP BY level, category ORDER BY level;
--   SELECT count(*) FROM questions;   -- harus 30
