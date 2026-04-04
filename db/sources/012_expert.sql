INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Эксперт',
    'html',
    'https://expert.ru',
    false,
    900,
    '{
        "urls": ["https://expert.ru/expert/"],
        "item_sel": "div.article-preview",
        "link_sel": "a.article-preview__title",
        "title_sel": "h1.article__title",
        "text_sel": "div.article__content",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO UPDATE SET
    is_active = EXCLUDED.is_active,
    type = EXCLUDED.type,
    config = EXCLUDED.config;
