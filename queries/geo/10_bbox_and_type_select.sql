-- MySQL 8.x
-- Выполнять в соответствующей базе: dataset_geo или dataset_nogeo.
-- Параметры в начале файлов должны совпадать при сравнении двух баз.
SET @min_lat = 62.00000;
SET @max_lat = 65.00000;
SET @min_lon = 52.00000;
SET @max_lon = 60.00000;
SET @type_id = 1;

SELECT id, name, type_id, category_id, faction_id, place_id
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
)
AND type_id = @type_id
ORDER BY id;
