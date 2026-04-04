INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Интерфакс (Telegram)',
    'telegram',
    'https://t.me/interfaxonline',
    true,
    300,
    '{
        "channels": ["interfaxonline"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
