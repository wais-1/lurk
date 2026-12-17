-- MySQL 8.x
-- Выполнять в соответствующей базе: dataset_geo или dataset_nogeo.
-- Параметры в начале файлов должны совпадать при сравнении двух баз.
SELECT type_id, COUNT(*) AS records_count
FROM record
GROUP BY type_id
ORDER BY type_id;
