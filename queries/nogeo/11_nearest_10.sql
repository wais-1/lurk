-- MySQL 8.x
-- Выполнять в соответствующей базе: dataset_geo или dataset_nogeo.
-- Параметры в начале файлов должны совпадать при сравнении двух баз.
SET @center_lat = 63.56175;
SET @center_lon = 56.00170;

SELECT
    id,
    name,
    6371000 * 2 * ASIN(SQRT(LEAST(1,
        POWER(SIN(RADIANS(lat - @center_lat) / 2), 2) +
        COS(RADIANS(@center_lat)) * COS(RADIANS(lat)) *
        POWER(SIN(RADIANS(lon - @center_lon) / 2), 2)
    ))) AS distance_m
FROM record
WHERE lat IS NOT NULL AND lon IS NOT NULL
ORDER BY distance_m
LIMIT 10;
