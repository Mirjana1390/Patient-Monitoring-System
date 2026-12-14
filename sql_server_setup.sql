USE master;
GO
IF DB_ID(N'patient_monitor') IS NULL
    CREATE DATABASE patient_monitor;
GO
USE patient_monitor;
GO
IF OBJECT_ID(N'dbo.users', N'U') IS NULL
    CREATE TABLE dbo.users (
        username VARCHAR(40) PRIMARY KEY,
        display_name NVARCHAR(100) NOT NULL,
        role VARCHAR(10) NOT NULL CHECK (role IN ('doctor', 'patient')),
        password_hash VARCHAR(255) NOT NULL,
        assigned_doctor VARCHAR(40) REFERENCES dbo.users(username)
    );

IF OBJECT_ID(N'dbo.settings', N'U') IS NULL
    CREATE TABLE dbo.settings (
        patient VARCHAR(40) NOT NULL REFERENCES dbo.users(username),
        metric NVARCHAR(40) NOT NULL,
        low FLOAT NOT NULL,
        high FLOAT NOT NULL,
        PRIMARY KEY (patient, metric),
        CHECK (low < high)
    );

IF OBJECT_ID(N'dbo.readings', N'U') IS NULL
    CREATE TABLE dbo.readings (
        id INT IDENTITY(1,1) PRIMARY KEY,
        patient VARCHAR(40) NOT NULL REFERENCES dbo.users(username),
        metric NVARCHAR(40) NOT NULL,
        value FLOAT NOT NULL,
        status VARCHAR(30) NOT NULL,
        recorded_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
    );

IF OBJECT_ID(N'dbo.messages', N'U') IS NULL
    CREATE TABLE dbo.messages (
        id INT IDENTITY(1,1) PRIMARY KEY,
        patient VARCHAR(40) NOT NULL REFERENCES dbo.users(username),
        reading_id INT NULL REFERENCES dbo.readings(id),
        body NVARCHAR(1000) NOT NULL,
        sent_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
    );
