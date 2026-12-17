-- MySQL 8.x
-- Выполнять в соответствующей базе: dataset_geo или dataset_nogeo.
-- Параметры в начале файлов должны совпадать при сравнении двух баз.
SELECT p.name AS place_name, COUNT(r.id) AS records_count
FROM place AS p
LEFT JOIN record AS r ON r.place_id = p.id
GROUP BY p.id, p.name
ORDER BY p.name;
