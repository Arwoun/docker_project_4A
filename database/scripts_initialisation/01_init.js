// Exécuté UNE SEULE FOIS par l'image officielle mongo, à la première
// initialisation du volume (dossier /docker-entrypoint-initdb.d).
// Crée la collection et un index unique sur job_id.
db = db.getSiblingDB(process.env.MONGO_INITDB_DATABASE || "ai_jobs");
db.createCollection("jobs");
db.jobs.createIndex({ job_id: 1 }, { unique: true });
print("Init : collection 'jobs' prête.");
