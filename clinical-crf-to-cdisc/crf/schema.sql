PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS study(id INTEGER PRIMARY KEY,name TEXT, filename TEXT, digest TEXT, config TEXT, blocks TEXT, issues TEXT, UNIQUE(name,filename,digest));
CREATE TABLE IF NOT EXISTS crf_form(study INTEGER REFERENCES study,id TEXT,name TEXT,visit TEXT,PRIMARY KEY(study,id));
CREATE TABLE IF NOT EXISTS crf_section(study INTEGER,id TEXT,form TEXT,name TEXT,PRIMARY KEY(study,id),FOREIGN KEY(study,form) REFERENCES crf_form);
CREATE TABLE IF NOT EXISTS data_point(study INTEGER REFERENCES study,id TEXT,revision INTEGER,payload TEXT,PRIMARY KEY(study,id));
CREATE TABLE IF NOT EXISTS data_point_occurrence(study INTEGER,dp TEXT,section TEXT,path TEXT,payload TEXT,PRIMARY KEY(study,path),FOREIGN KEY(study,dp) REFERENCES data_point,FOREIGN KEY(study,section) REFERENCES crf_section);
CREATE TABLE IF NOT EXISTS mapping(study INTEGER,dp TEXT,payload TEXT,FOREIGN KEY(study,dp) REFERENCES data_point);
CREATE TABLE IF NOT EXISTS review_history(study INTEGER,dp TEXT,revision INTEGER,actor TEXT,reason TEXT,prior TEXT,current TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(study,dp,revision),FOREIGN KEY(study,dp) REFERENCES data_point);
