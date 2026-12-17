-- MySQL 8.x
-- Выполнять в соответствующей базе: dataset_geo или dataset_nogeo.
-- Параметры в начале файлов должны совпадать при сравнении двух баз.
SET @min_lat = 63.00000;
SET @max_lat = 64.00000;
SET @min_lon = 55.00000;
SET @max_lon = 57.00000;

SELECT COUNT(*) AS records_count
FROM record
WHERE MBRContains(
    ST_GeomFromText(
        CONCAT('POLYGON((',
            @min_lon, ' ', @min_lat, ',',
            @max_lon, ' ', @min_lat, ',',
            @max_lon, ' ', @max_lat, ',',
            @min_lon, ' ', @max_lat, ',',
            @min_lon, ' ', @min_lat,
        '))'), 4326
    ),
    geom
);
