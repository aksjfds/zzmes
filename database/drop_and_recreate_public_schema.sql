-- 开发库重建入口，后续文件由重建脚本在同一事务内执行。

DROP SCHEMA public CASCADE;

CREATE SCHEMA public;

GRANT ALL ON SCHEMA public TO CURRENT_USER;

GRANT ALL ON SCHEMA public TO public;
