-- phpMyAdmin SQL Dump
-- version 5.2.2deb1+deb13u1
-- https://www.phpmyadmin.net/
--
-- Хост: localhost:3306
-- Время создания: Дек 14 2026 г., 13:20
-- Версия сервера: 11.8.6-MariaDB-0+deb13u1 from Debian
-- Версия PHP: 8.4.16

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- База данных: `dataset_geo`
--

-- --------------------------------------------------------

--
-- Структура таблицы `ability`
--

CREATE TABLE `ability` (
  `id` int(11) NOT NULL COMMENT 'Уникальный идентификатор способности',
  `name` varchar(255) NOT NULL COMMENT 'Название способности'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_uca1400_ai_ci COMMENT='Справочник способностей объектов';

-- --------------------------------------------------------

--
-- Структура таблицы `category`
--

CREATE TABLE `category` (
  `id` int(11) NOT NULL COMMENT 'Уникальный идентификатор категории',
  `name` varchar(150) NOT NULL COMMENT 'Название категории объекта'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_uca1400_ai_ci COMMENT='Справочник категорий объектов';

-- --------------------------------------------------------

--
-- Структура таблицы `faction`
--

CREATE TABLE `faction` (
  `id` int(11) NOT NULL COMMENT 'Уникальный идентификатор фракции',
  `name` varchar(150) NOT NULL COMMENT 'Название фракции',
  `parent_id` int(11) DEFAULT NULL COMMENT 'Идентификатор родительской фракции'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_uca1400_ai_ci COMMENT='Фракции и подфракции мира Лукоморья';

-- --------------------------------------------------------

--
-- Структура таблицы `image`
--

CREATE TABLE `image` (
  `id` int(11) NOT NULL COMMENT 'Уникальный идентификатор изображения',
  `filename` varchar(255) DEFAULT NULL COMMENT 'Имя файла изображения',
  `source_url` varchar(1000) DEFAULT NULL COMMENT 'Ссылка на источник изображения'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_uca1400_ai_ci COMMENT='Изображения объектов датасета';

-- --------------------------------------------------------

--
-- Структура таблицы `place`
--

CREATE TABLE `place` (
  `id` int(11) NOT NULL COMMENT 'Уникальный идентификатор населённого пункта',
  `name` varchar(150) NOT NULL COMMENT 'Название населённого пункта',
  `geom` point NOT NULL COMMENT 'Географические координаты населённого пункта, SRID 4326'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_uca1400_ai_ci COMMENT='Населённые пункты и их географическое положение';

-- --------------------------------------------------------

--
-- Структура таблицы `record`
--

CREATE TABLE `record` (
  `id` varchar(30) NOT NULL COMMENT 'Исходный или сгенерированный идентификатор объекта',
  `type_id` int(11) NOT NULL COMMENT 'Ссылка на тип объекта',
  `category_id` int(11) NOT NULL COMMENT 'Ссылка на категорию объекта',
  `faction_id` int(11) NOT NULL COMMENT 'Ссылка на фракцию',
  `place_id` int(11) NOT NULL COMMENT 'Ссылка на населённый пункт',
  `image_id` int(11) DEFAULT NULL COMMENT 'Ссылка на изображение',
  `name` varchar(255) NOT NULL COMMENT 'Название объекта на русском языке',
  `name_orig` varchar(255) DEFAULT NULL COMMENT 'Оригинальное название объекта',
  `description` text DEFAULT NULL COMMENT 'Описание объекта',
  `danger_level` varchar(50) DEFAULT NULL COMMENT 'Уровень опасности объекта',
  `first_appearance` varchar(255) DEFAULT NULL COMMENT 'Первое появление объекта',
  `geom` point NOT NULL COMMENT 'Географические координаты объекта, SRID 4326'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_uca1400_ai_ci COMMENT='Основная таблица персонажей, существ, локаций и других объектов';

-- --------------------------------------------------------

--
-- Структура таблицы `record_ability`
--

CREATE TABLE `record_ability` (
  `record_id` varchar(30) NOT NULL COMMENT 'Идентификатор объекта',
  `ability_id` int(11) NOT NULL COMMENT 'Идентификатор способности'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_uca1400_ai_ci COMMENT='Связующая таблица объектов и их способностей';

-- --------------------------------------------------------

--
-- Структура таблицы `record_type`
--

CREATE TABLE `record_type` (
  `id` int(11) NOT NULL COMMENT 'Уникальный идентификатор типа',
  `name` varchar(100) NOT NULL COMMENT 'Название типа объекта: персонаж, локация, существо и т.д.'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_uca1400_ai_ci COMMENT='Справочник типов объектов датасета';

--
-- Индексы сохранённых таблиц
--

--
-- Индексы таблицы `ability`
--
ALTER TABLE `ability`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `name` (`name`);

--
-- Индексы таблицы `category`
--
ALTER TABLE `category`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `name` (`name`);

--
-- Индексы таблицы `faction`
--
ALTER TABLE `faction`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `name` (`name`),
  ADD KEY `fk_faction_parent` (`parent_id`);

--
-- Индексы таблицы `image`
--
ALTER TABLE `image`
  ADD PRIMARY KEY (`id`);

--
-- Индексы таблицы `place`
--
ALTER TABLE `place`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `name` (`name`),
  ADD SPATIAL KEY `idx_place_geom` (`geom`);

--
-- Индексы таблицы `record`
--
ALTER TABLE `record`
  ADD PRIMARY KEY (`id`),
  ADD KEY `fk_record_image` (`image_id`),
  ADD SPATIAL KEY `idx_record_geom` (`geom`),
  ADD KEY `idx_record_type` (`type_id`),
  ADD KEY `idx_record_category` (`category_id`),
  ADD KEY `idx_record_faction` (`faction_id`),
  ADD KEY `idx_record_place` (`place_id`);

--
-- Индексы таблицы `record_ability`
--
ALTER TABLE `record_ability`
  ADD PRIMARY KEY (`record_id`,`ability_id`),
  ADD KEY `fk_record_ability_ability` (`ability_id`);

--
-- Индексы таблицы `record_type`
--
ALTER TABLE `record_type`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `name` (`name`);

--
-- AUTO_INCREMENT для сохранённых таблиц
--

--
-- AUTO_INCREMENT для таблицы `ability`
--
ALTER TABLE `ability`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'Уникальный идентификатор способности';

--
-- AUTO_INCREMENT для таблицы `category`
--
ALTER TABLE `category`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'Уникальный идентификатор категории';

--
-- AUTO_INCREMENT для таблицы `faction`
--
ALTER TABLE `faction`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'Уникальный идентификатор фракции';

--
-- AUTO_INCREMENT для таблицы `image`
--
ALTER TABLE `image`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'Уникальный идентификатор изображения';

--
-- AUTO_INCREMENT для таблицы `place`
--
ALTER TABLE `place`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'Уникальный идентификатор населённого пункта';

--
-- AUTO_INCREMENT для таблицы `record_type`
--
ALTER TABLE `record_type`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'Уникальный идентификатор типа';

--
-- Ограничения внешнего ключа сохраненных таблиц
--

--
-- Ограничения внешнего ключа таблицы `faction`
--
ALTER TABLE `faction`
  ADD CONSTRAINT `fk_faction_parent` FOREIGN KEY (`parent_id`) REFERENCES `faction` (`id`) ON DELETE SET NULL ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `record`
--
ALTER TABLE `record`
  ADD CONSTRAINT `fk_record_category` FOREIGN KEY (`category_id`) REFERENCES `category` (`id`),
  ADD CONSTRAINT `fk_record_faction` FOREIGN KEY (`faction_id`) REFERENCES `faction` (`id`),
  ADD CONSTRAINT `fk_record_image` FOREIGN KEY (`image_id`) REFERENCES `image` (`id`) ON DELETE SET NULL ON UPDATE CASCADE,
  ADD CONSTRAINT `fk_record_place` FOREIGN KEY (`place_id`) REFERENCES `place` (`id`),
  ADD CONSTRAINT `fk_record_type` FOREIGN KEY (`type_id`) REFERENCES `record_type` (`id`);

--
-- Ограничения внешнего ключа таблицы `record_ability`
--
ALTER TABLE `record_ability`
  ADD CONSTRAINT `fk_record_ability_ability` FOREIGN KEY (`ability_id`) REFERENCES `ability` (`id`) ON DELETE CASCADE ON UPDATE CASCADE,
  ADD CONSTRAINT `fk_record_ability_record` FOREIGN KEY (`record_id`) REFERENCES `record` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
