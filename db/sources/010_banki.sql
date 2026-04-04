INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Banki.ru',
    'html',
    'https://www.banki.ru',
    false,
    600,
    '{
        "urls": ["https://www.banki.ru/news/lenta/"],
        "item_sel": "article.news-list-item",
        "link_sel": "a.news-list-item__title",
        "title_sel": "h1.article__title",
        "text_sel": "div.article__text",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO UPDATE SET
    is_active = EXCLUDED.is_active,
    type = EXCLUDED.type,
    config = EXCLUDED.config;
