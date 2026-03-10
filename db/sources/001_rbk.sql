INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'РБК Экономика',
    'html',
    'https://www.rbc.ru',
    true,
    300,
    '{
        "urls": ["https://www.rbc.ru/economics/"],
        "item_sel": "a.news-feed__item",
        "link_sel": "a.news-feed__item",
        "title_sel": "h1.article__header__title",
        "text_sel": "div.article__text",
        "date_sel": "time.article__header__date",
        "date_attr": "datetime",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;