import db

con = db.connect()
db.create_user(con, "admin", "admin123", "Administrator", "admin")
cid = db.create_user(con, "client1", "1234", "Sample Client", "client")

people = [  # name, rating_sum, rating_count, bio, portfolio, {skill: price}
    ("Ana", 24, 5, "BS IT student. Posters, logos and short promo videos.", "behance.net/ana",
     {"graphic design": 400, "video editing": 700}),
    ("Ben", 21, 5, "Fast and affordable designs for student orgs.", "",
     {"graphic design": 300, "website creation": 1200}),
    ("Cara", 24.5, 5, "Brand identity and layout. Premium quality.", "cara-designs.com",
     {"graphic design": 600}),
    ("Dan", 19.5, 5, "Social media pages and basic design.", "",
     {"graphic design": 450, "social media management": 350}),
]
ids = {}
for name, rsum, rcount, bio, url, skills in people:
    uid = db.create_user(con, name.lower(), "1234", name, "freelancer")
    fid = db.save_profile(con, uid, bio, url, skills)
    con.execute("UPDATE freelancers SET rating_sum=?, rating_count=?, rating=? WHERE id=?",
                (rsum, rcount, rsum / rcount, fid))
    ids[name] = fid
con.commit()

# sample jobs so "My Jobs" is not empty
db.create_job(con, cid, ids["Ben"], "graphic design", 500, "Poster for our org event")
j = db.create_job(con, cid, ids["Dan"], "social media management", 400, "Manage our Facebook page")
db.update_job_status(con, con.execute("SELECT user_id FROM freelancers WHERE id=?", (ids["Dan"],)).fetchone()[0], j, "accepted")
db.update_job_status(con, con.execute("SELECT user_id FROM freelancers WHERE id=?", (ids["Dan"],)).fetchone()[0], j, "done")

print("Seeded.")
print("Admin:       admin / admin123")
print("Client:      client1 / 1234")
print("Freelancers: ana, ben, cara, dan / 1234")