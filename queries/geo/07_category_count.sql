-- MySQL 8.x
-- Выполнять в соответствующей базе: dataset_geo или dataset_nogeo.
-- Параметры в начале файлов должны совпадать при сравнении двух баз.
SELECT category_id, COUNT(*) AS records_count
FROM record
GROUP BY category_id
ORDER BY category_id;
