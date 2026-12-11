-- CampusResale – MySQL schema
CREATE DATABASE IF NOT EXISTS campusresale CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE campusresale;

CREATE TABLE IF NOT EXISTS users (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  full_name     VARCHAR(100) NOT NULL,
  email         VARCHAR(150) NOT NULL UNIQUE,
  college_id    VARCHAR(40)  NOT NULL UNIQUE,
  department    VARCHAR(100) NULL,
  study_year    TINYINT      NULL,
  phone         VARCHAR(20)  NULL,
  bio           VARCHAR(300) NULL,
  password_hash VARCHAR(255) NOT NULL,
  role          ENUM('student','admin') NOT NULL DEFAULT 'student',
  is_verified   TINYINT(1)   NOT NULL DEFAULT 0,
  is_active     TINYINT(1)   NOT NULL DEFAULT 1,
  created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS categories (
  id        INT AUTO_INCREMENT PRIMARY KEY,
  name      VARCHAR(60) NOT NULL UNIQUE,
  icon      VARCHAR(16) NOT NULL DEFAULT '📦',
  is_active TINYINT(1)  NOT NULL DEFAULT 1
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS products (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  seller_id       INT NOT NULL,
  category_id     INT NOT NULL,
  title           VARCHAR(120) NOT NULL,
  description     TEXT NULL,
  price           DECIMAL(10,2) NOT NULL,
  condition_type  ENUM('New','Like New','Good','Used') NOT NULL DEFAULT 'Good',
  listing_type    ENUM('sell','rent') NOT NULL DEFAULT 'sell',
  rent_period     ENUM('day','week','month') NULL,
  is_available    TINYINT(1) NOT NULL DEFAULT 1,
  available_from  DATE NULL,
  contact_phone   VARCHAR(20) NULL,
  pickup_location VARCHAR(150) NOT NULL,
  status          ENUM('pending','active','rejected','sold','removed') NOT NULL DEFAULT 'pending',
  is_featured     TINYINT(1) NOT NULL DEFAULT 0,
  views           INT NOT NULL DEFAULT 0,
  created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_products_seller   FOREIGN KEY (seller_id)   REFERENCES users(id)      ON DELETE CASCADE,
  CONSTRAINT fk_products_category FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE RESTRICT,
  INDEX idx_products_status (status),
  INDEX idx_products_category (category_id),
  INDEX idx_products_seller (seller_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS product_images (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  product_id INT NOT NULL,
  filename   VARCHAR(100) NOT NULL,
  position   INT NOT NULL DEFAULT 0,
  CONSTRAINT fk_images_product FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS wishlist (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  user_id    INT NOT NULL,
  product_id INT NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_wishlist (user_id, product_id),
  CONSTRAINT fk_wishlist_user    FOREIGN KEY (user_id)    REFERENCES users(id)    ON DELETE CASCADE,
  CONSTRAINT fk_wishlist_product FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS messages (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  sender_id   INT NOT NULL,
  receiver_id INT NOT NULL,
  product_id  INT NOT NULL,
  body        VARCHAR(1000) NOT NULL,
  is_read     TINYINT(1) NOT NULL DEFAULT 0,
  created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_messages_sender   FOREIGN KEY (sender_id)   REFERENCES users(id)    ON DELETE CASCADE,
  CONSTRAINT fk_messages_receiver FOREIGN KEY (receiver_id) REFERENCES users(id)    ON DELETE CASCADE,
  CONSTRAINT fk_messages_product  FOREIGN KEY (product_id)  REFERENCES products(id) ON DELETE CASCADE,
  INDEX idx_messages_receiver (receiver_id, is_read)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inquiries (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  product_id INT NOT NULL,
  buyer_id   INT NOT NULL,
  seller_id  INT NOT NULL,
  message    VARCHAR(1000) NULL,
  status     ENUM('open','closed') NOT NULL DEFAULT 'open',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_inquiry (product_id, buyer_id),
  CONSTRAINT fk_inquiries_product FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
  CONSTRAINT fk_inquiries_buyer   FOREIGN KEY (buyer_id)   REFERENCES users(id)    ON DELETE CASCADE,
  CONSTRAINT fk_inquiries_seller  FOREIGN KEY (seller_id)  REFERENCES users(id)    ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reviews (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  seller_id   INT NOT NULL,
  reviewer_id INT NOT NULL,
  rating      TINYINT NOT NULL,
  comment     VARCHAR(500) NULL,
  created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_review (seller_id, reviewer_id),
  CONSTRAINT fk_reviews_seller   FOREIGN KEY (seller_id)   REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_reviews_reviewer FOREIGN KEY (reviewer_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT chk_rating CHECK (rating BETWEEN 1 AND 5)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reports (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  product_id  INT NOT NULL,
  reporter_id INT NOT NULL,
  reason      VARCHAR(60) NOT NULL,
  details     VARCHAR(500) NULL,
  status      ENUM('open','resolved','dismissed') NOT NULL DEFAULT 'open',
  created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_reports_product  FOREIGN KEY (product_id)  REFERENCES products(id) ON DELETE CASCADE,
  CONSTRAINT fk_reports_reporter FOREIGN KEY (reporter_id) REFERENCES users(id)    ON DELETE CASCADE
) ENGINE=InnoDB;
