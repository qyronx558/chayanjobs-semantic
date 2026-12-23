-- The columns of the website's database that the index reads, with the same types.
CREATE TYPE "ModerationStatus" AS ENUM ('PENDING', 'APPROVED', 'REJECTED');
CREATE TYPE "JobStatus" AS ENUM ('ACTIVE', 'EXPIRED', 'UPCOMING');
CREATE TYPE "RemotePolicy" AS ENUM ('ONSITE', 'HYBRID', 'REMOTE');

CREATE TABLE "Department" (id text PRIMARY KEY, name text NOT NULL);
CREATE TABLE "Category" (id text PRIMARY KEY, name text NOT NULL);
CREATE TABLE "State" (id text PRIMARY KEY, name text NOT NULL);
CREATE TABLE "Company" (
    id text PRIMARY KEY, name text NOT NULL, slug text NOT NULL, industry text, hq text, description text,
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01'
);
CREATE TABLE "BlogCategory" (id text PRIMARY KEY, name text NOT NULL);
INSERT INTO "Department" VALUES ('department', 'Indian Railways');
INSERT INTO "Category" VALUES ('category', 'Technical');
INSERT INTO "State" VALUES ('state', 'Bihar');
INSERT INTO "Company" (id, name, slug) VALUES ('company', 'Acme', 'acme');
INSERT INTO "BlogCategory" VALUES ('blog-category', 'Guides');

CREATE TABLE "Job" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL,
    "departmentId" text NOT NULL DEFAULT 'department' REFERENCES "Department",
    "categoryId" text NOT NULL DEFAULT 'category' REFERENCES "Category",
    "stateId" text REFERENCES "State",
    "advertisementNo" text, salary text, location text, "ageLimit" text, education text,
    "selectionProcess" text, "howToApply" text, summary text,
    status "JobStatus" NOT NULL DEFAULT 'ACTIVE', "lastDate" timestamp,
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01', "updatedAt" timestamp NOT NULL DEFAULT '2026-12-01',
    moderation "ModerationStatus" NOT NULL DEFAULT 'APPROVED'
);
CREATE TABLE "PrivateJob" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL,
    "companyId" text NOT NULL DEFAULT 'company' REFERENCES "Company",
    category text, description text, location text, city text, experience text, qualification text,
    skills text[], "isFresherFriendly" boolean NOT NULL DEFAULT false, "isWalkIn" boolean NOT NULL DEFAULT false,
    "remotePolicy" "RemotePolicy", "feedId" text, "lastDate" timestamp, status text NOT NULL DEFAULT 'ACTIVE',
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01', moderation "ModerationStatus" NOT NULL DEFAULT 'APPROVED'
);
CREATE TABLE "Result" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL, description text,
    "departmentId" text NOT NULL DEFAULT 'department' REFERENCES "Department",
    "categoryId" text NOT NULL DEFAULT 'category' REFERENCES "Category",
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01', moderation "ModerationStatus" NOT NULL DEFAULT 'APPROVED'
);
CREATE TABLE "AdmitCard" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL, description text,
    "departmentId" text NOT NULL DEFAULT 'department' REFERENCES "Department",
    "categoryId" text NOT NULL DEFAULT 'category' REFERENCES "Category",
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01', moderation "ModerationStatus" NOT NULL DEFAULT 'APPROVED'
);
CREATE TABLE "AnswerKey" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL, description text,
    "departmentId" text NOT NULL DEFAULT 'department' REFERENCES "Department",
    "categoryId" text NOT NULL DEFAULT 'category' REFERENCES "Category",
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01', moderation "ModerationStatus" NOT NULL DEFAULT 'APPROVED'
);
CREATE TABLE "Syllabus" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL, description text, subjects text,
    "departmentId" text NOT NULL DEFAULT 'department' REFERENCES "Department",
    "categoryId" text NOT NULL DEFAULT 'category' REFERENCES "Category",
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01', moderation "ModerationStatus" NOT NULL DEFAULT 'APPROVED'
);
CREATE TABLE "Admission" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL, description text, "lastDate" timestamp,
    "departmentId" text NOT NULL DEFAULT 'department' REFERENCES "Department",
    "categoryId" text NOT NULL DEFAULT 'category' REFERENCES "Category",
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01', moderation "ModerationStatus" NOT NULL DEFAULT 'APPROVED'
);
CREATE TABLE "Notification" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL, content text, type text,
    "categoryId" text NOT NULL DEFAULT 'category' REFERENCES "Category",
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01'
);
CREATE TABLE "BlogPost" (
    id text PRIMARY KEY, title text NOT NULL, slug text NOT NULL, excerpt text, content text, tags text,
    "categoryId" text REFERENCES "BlogCategory", published boolean NOT NULL DEFAULT true,
    "createdAt" timestamp NOT NULL DEFAULT '2026-12-01', moderation "ModerationStatus" NOT NULL DEFAULT 'APPROVED'
);
