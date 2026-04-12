INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'РИА Новости',
    'html',
    'https://ria.ru',
    true,
    300,
    '{
        "urls": ["https://ria.ru/economy/"],
        "item_sel": "div.list-item",
        "link_sel": "a.list-item__title",
        "title_sel": "h1.article__title",
        "text_sel": "div.article__body",
        "date_sel": "div.article__info-date time",
        "date_attr": "datetime",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
