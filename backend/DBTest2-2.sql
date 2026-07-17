-- phpMyAdmin SQL Dump
-- version 5.2.1
-- https://www.phpmyadmin.net/
--
-- Host: localhost
-- Generation Time: Jun 12, 2026 at 11:08 AM
-- Server version: 10.4.28-MariaDB
-- PHP Version: 8.2.4

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- Database: `DBTest2`
--

-- --------------------------------------------------------

--
-- Table structure for table `facial_features`
--

CREATE TABLE `facial_features` (
  `feature_id` int(11) NOT NULL,
  `eye_ratio` float DEFAULT NULL,
  `nose_ratio` float DEFAULT NULL,
  `mouth_ratio` float DEFAULT NULL,
  `jaw_ratio` float DEFAULT NULL,
  `face_ratio` float DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- Dumping data for table `facial_features`
--

INSERT INTO `facial_features` (`feature_id`, `eye_ratio`, `nose_ratio`, `mouth_ratio`, `jaw_ratio`, `face_ratio`, `created_at`) VALUES
(1, 0.3, 0.35, 0.25, 0.15, 1, '2026-06-11 06:46:10'),
(3, 0.3, 0.35, 0.25, 0.15, 1, '2026-06-12 09:04:45');

-- --------------------------------------------------------

--
-- Table structure for table `identity_information`
--

CREATE TABLE `identity_information` (
  `identity_id` int(11) NOT NULL,
  `document_type` varchar(50) DEFAULT NULL,
  `document_number` varchar(100) DEFAULT NULL,
  `full_name` varchar(100) DEFAULT NULL,
  `dob` date DEFAULT NULL,
  `gender` varchar(20) DEFAULT NULL,
  `address` text DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- Dumping data for table `identity_information`
--

INSERT INTO `identity_information` (`identity_id`, `document_type`, `document_number`, `full_name`, `dob`, `gender`, `address`, `created_at`) VALUES
(1, 'DRIVING LICENCE', 'KL2220230003997', 'MEHTHAB YASIR', '2005-03-02', NULL, NULL, '2026-06-11 09:27:23'),
(3, 'DRIVING LICENCE', 'KL2220230003997', 'MEHTHAB YASIR', '2005-03-02', NULL, NULL, '2026-06-12 09:05:21');

-- --------------------------------------------------------

--
-- Table structure for table `person`
--

CREATE TABLE `person` (
  `person_id` int(11) NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp(),
  `user_code` varchar(50) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- Dumping data for table `person`
--

INSERT INTO `person` (`person_id`, `created_at`, `user_code`) VALUES
(1, '2026-06-11 06:27:15', 'USER_001');

-- --------------------------------------------------------

--
-- Table structure for table `users`
--

CREATE TABLE `users` (
  `user_id` int(11) NOT NULL,
  `username` varchar(50) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `role` enum('ADMIN','CENTER_USER') NOT NULL,
  `center_name` varchar(100) DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- --------------------------------------------------------

--
-- Table structure for table `verification_logs`
--

CREATE TABLE `verification_logs` (
  `log_id` int(11) NOT NULL,
  `person_id` int(11) NOT NULL,
  `center_name` varchar(100) DEFAULT NULL,
  `euclidean_distance` float DEFAULT NULL,
  `cosine_similarity` float DEFAULT NULL,
  `final_similarity_score` float DEFAULT NULL,
  `verification_status` varchar(20) DEFAULT NULL,
  `verification_time` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- Indexes for dumped tables
--

--
-- Indexes for table `facial_features`
--
ALTER TABLE `facial_features`
  ADD PRIMARY KEY (`feature_id`);

--
-- Indexes for table `identity_information`
--
ALTER TABLE `identity_information`
  ADD PRIMARY KEY (`identity_id`);

--
-- Indexes for table `person`
--
ALTER TABLE `person`
  ADD PRIMARY KEY (`person_id`),
  ADD UNIQUE KEY `user_code` (`user_code`);

--
-- Indexes for table `users`
--
ALTER TABLE `users`
  ADD PRIMARY KEY (`user_id`),
  ADD UNIQUE KEY `username` (`username`);

--
-- Indexes for table `verification_logs`
--
ALTER TABLE `verification_logs`
  ADD PRIMARY KEY (`log_id`),
  ADD KEY `person_id` (`person_id`);

--
-- AUTO_INCREMENT for dumped tables
--

--
-- AUTO_INCREMENT for table `facial_features`
--
ALTER TABLE `facial_features`
  MODIFY `feature_id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=4;

--
-- AUTO_INCREMENT for table `person`
--
ALTER TABLE `person`
  MODIFY `person_id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=2;

--
-- AUTO_INCREMENT for table `users`
--
ALTER TABLE `users`
  MODIFY `user_id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `verification_logs`
--
ALTER TABLE `verification_logs`
  MODIFY `log_id` int(11) NOT NULL AUTO_INCREMENT;

--
-- Constraints for dumped tables
--

--
-- Constraints for table `verification_logs`
--
ALTER TABLE `verification_logs`
  ADD CONSTRAINT `verification_logs_ibfk_1` FOREIGN KEY (`person_id`) REFERENCES `person` (`person_id`) ON DELETE CASCADE;
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
