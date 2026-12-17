-- MySQL 8.x
-- Выполнять в соответствующей базе: dataset_geo или dataset_nogeo.
-- Параметры в начале файлов должны совпадать при сравнении двух баз.
SET @center_lat = 63.56175;
SET @center_lon = 56.00170;
SET @radius_m = 10000;
SET @lat_delta = @radius_m / 111320;
SET @lon_delta = @radius_m / (111320 * COS(RADIANS(@center_lat)));

SELECT COUNT(*) AS records_count
FROM record
WHERE MBRContains(
    ST_GeomFromText(
        CONCAT('POLYGON((',
            @center_lon - @lon_delta, ' ', @center_lat - @lat_delta, ',',
            @center_lon + @lon_delta, ' ', @center_lat - @lat_delta, ',',
            @center_lon + @lon_delta, ' ', @center_lat + @lat_delta, ',',
            @center_lon - @lon_delta, ' ', @center_lat + @lat_delta, ',',
            @center_lon - @lon_delta, ' ', @center_lat - @lat_delta,
        '))'), 4326
    ),
    geom
)
AND 6371000 * 2 * ASIN(SQRT(LEAST(1,
    POWER(SIN(RADIANS(ST_Y(geom) - @center_lat) / 2), 2) +
    COS(RADIANS(@center_lat)) * COS(RADIANS(ST_Y(geom))) *
    POWER(SIN(RADIANS(ST_X(geom) - @center_lon) / 2), 2)
))) <= @radius_m;
