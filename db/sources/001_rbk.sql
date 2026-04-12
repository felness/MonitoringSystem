INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'РБК Экономика',
    'html',
    'https://www.rbc.ru',
    false,
    300,
    '{
        "urls": ["https://www.rbc.ru/economics/"],
        "item_sel": "a.news-feed__item",
        "link_sel": "a.news-feed__item",
        "title_sel": "h1.article__header__title",
        "text_sel": "div.article__text",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO UPDATE SET
    is_active = EXCLUDED.is_active,
    type = EXCLUDED.type,
    config = EXCLUDED.config;
