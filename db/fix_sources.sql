UPDATE source SET is_active = false WHERE name IN ('РБК Экономика', 'Banki.ru', 'Эксперт');

UPDATE source SET type='rss', config='{"urls":["https://www.kommersant.ru/RSS/news.xml"],"follow_links":false,"lang":"ru"}'::jsonb WHERE name='Коммерсантъ';
UPDATE source SET type='rss', config='{"urls":["https://www.vedomosti.ru/rss/news"],"follow_links":false,"lang":"ru"}'::jsonb WHERE name='Ведомости';
UPDATE source SET type='rss', config='{"urls":["https://tass.ru/rss/v2.xml"],"category_filter":["экономик","бизнес","финанс"],"follow_links":false,"lang":"ru"}'::jsonb WHERE name='ТАСС';
UPDATE source SET type='rss', config='{"urls":["https://iz.ru/rss/"],"follow_links":false,"lang":"ru"}'::jsonb WHERE name='Известия';
UPDATE source SET type='rss', config='{"urls":["https://www.ng.ru/rss/"],"follow_links":false,"lang":"ru"}'::jsonb WHERE name='Независимая газета';
UPDATE source SET type='rss', config='{"urls":["https://www.cnews.ru/inc/rss/news.xml"],"follow_links":false,"lang":"ru"}'::jsonb WHERE name='CNews';

UPDATE source SET config='{"urls":["https://www.interfax.ru/business/"],"item_sel":"div.timeline__group","link_sel":"a","title_sel":"h1","text_sel":"article","date_sel":"time[datetime]","date_attr":"datetime","lang":"ru"}'::jsonb WHERE name='Интерфакс';
UPDATE source SET config='{"urls":["https://www.fontanka.ru/business/"],"item_sel":"a[title][href*=\"fontanka.ru/20\"]","title_sel":"h1","text_sel":"#articleBody","date_sel":"time[datetime]","date_attr":"datetime","lang":"ru"}'::jsonb WHERE name='Фонтанка';

SELECT id, name, type, is_active FROM source ORDER BY id;
