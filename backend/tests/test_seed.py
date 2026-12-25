from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Base, Lab, Submission, User
from app.seed import LABS, _add_lab, seed_if_empty


def test_seed_adds_new_lab_without_overwriting_existing_data(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'existing.db'}")
    Base.metadata.create_all(bind=engine)
    db_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = db_factory()
    try:
        instructor = User(
            id="existing-instructor",
            email="instructor@autolab.local",
            full_name="Existing Instructor",
            password_hash="keep-this-hash",
            role="instructor",
        )
        student = User(
            id="existing-student",
            email="student@autolab.local",
            full_name="Existing Student",
            password_hash="keep-this-student-hash",
            role="student",
        )
        db.add_all([instructor, student])
        existing_labs = [_add_lab(db, spec) for spec in LABS[:3]]
        db.flush()
        submission = Submission(
            id="existing-submission",
            lab_id=existing_labs[0].id,
            student_id=student.id,
        )
        db.add(submission)
        db.commit()

        assert seed_if_empty(db) is True
        db.commit()

        assert db.query(Lab).count() == 4
        assert db.query(User).filter_by(id=instructor.id).one().password_hash == "keep-this-hash"
        assert db.query(User).filter_by(id=student.id).one().password_hash == "keep-this-student-hash"
        assert db.query(Submission).filter_by(id="existing-submission").one().lab_id == existing_labs[0].id
        control_lab = db.query(Lab).filter_by(code="CS-401").one()
        assert control_lab.artifact_family == "F3"
    finally:
        db.close()
        engine.dispose()
