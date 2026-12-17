-- MySQL 8.x
-- Выполнять в соответствующей базе: dataset_geo или dataset_nogeo.
-- Параметры в начале файлов должны совпадать при сравнении двух баз.
SET @min_lat = 62.00000;
SET @max_lat = 65.00000;
SET @min_lon = 52.00000;
SET @max_lon = 60.00000;
SET @faction_id = 1;

SELECT COUNT(*) AS records_count
FROM record
WHERE lat BETWEEN @min_lat AND @max_lat
  AND lon BETWEEN @min_lon AND @max_lon
  AND faction_id = @faction_id;
