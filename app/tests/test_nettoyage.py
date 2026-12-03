"""
Tests unitaires du nettoyage des données (fonction clean de app/import_data.py).

Lancer les tests dans le conteneur d'import (rien à installer sur le PC) :
    docker compose run --rm --no-deps importer python -m unittest discover -s tests -v

Chaque test construit un petit tableau de quelques offres, appelle le nettoyage
et vérifie le résultat attendu.
"""

import os
import sys
import unittest

import pandas as pd

# import_data.py est dans le dossier parent (app/)
ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(ICI, ".."))

import import_data  # noqa: E402


def offre(**modifications):
    """Renvoie une offre valide (une ligne du CSV) ; on peut changer certains champs."""
    ligne = {
        "job_id": "AIJOB0001",
        "job_title": "Prompt Engineer",
        "job_category": "AI Engineering",
        "experience_level": "Senior (6-9 yrs)",
        "years_of_experience": 7,
        "education_required": "Master's",
        "annual_salary_usd": 166000.0,
        "salary_min_usd": 90000,
        "salary_max_usd": 200000,
        "city": "London",
        "country": "UK",
        "remote_work": "Hybrid",
        "company_size": "Enterprise (5000+)",
        "industry": "Finance",
        "required_skills": "Python|NLP|Cloud",
        "ai_salary_premium_pct": 5.4,
        "demand_score": 82,
        "demand_growth_yoy_pct": 11.6,
        "benefits_score_10": 6.2,
        "posting_year": 2026,
        "posting_month": 1,
        "is_senior": 1,
        "is_remote_friendly": 1,
        "is_llm_role": 1,
        "salary_tier": "Upper-Mid ($150-200k)",
    }
    for cle in modifications:
        ligne[cle] = modifications[cle]
    return ligne


def nettoyer(lignes):
    """Raccourci : construit le DataFrame puis appelle clean()."""
    return import_data.clean(pd.DataFrame(lignes))


class TestFonctionsSimples(unittest.TestCase):

    def test_competences_sans_doublon_et_triees(self):
        resultat = import_data.parse_skills("SQL|Python| Python |")
        self.assertEqual(resultat, ["Python", "SQL"])

    def test_tranche_de_salaire_aux_bornes(self):
        self.assertEqual(import_data.salary_tier_from_amount(100000), "Entry")
        self.assertEqual(import_data.salary_tier_from_amount(150000), "Mid")
        self.assertEqual(import_data.salary_tier_from_amount(200000), "Upper-Mid")
        self.assertEqual(import_data.salary_tier_from_amount(300000), "Senior")
        self.assertEqual(import_data.salary_tier_from_amount(300001), "Elite")


class TestNettoyage(unittest.TestCase):

    def test_offre_valide_conservee(self):
        df, rapport = nettoyer([offre()])
        self.assertEqual(rapport["rows_after"], 1)
        self.assertEqual(df.iloc[0]["experience_level"], "Senior")
        self.assertEqual(df.iloc[0]["experience_label"], "Senior (6-9 yrs)")
        self.assertEqual(df.iloc[0]["required_skills"], ["Cloud", "NLP", "Python"])
        self.assertEqual(df.iloc[0]["nb_skills"], 3)

    def test_doublon_job_id_supprime(self):
        df, rapport = nettoyer([offre(), offre(city="Paris")])
        self.assertEqual(rapport["duplicate_job_id"], 1)
        self.assertEqual(len(df), 1)

    def test_salaire_manquant_compte(self):
        df, rapport = nettoyer([offre(), offre(job_id="AIJOB0002", annual_salary_usd=None)])
        self.assertEqual(rapport["missing_values"]["annual_salary_usd"], 1)

    def test_salaire_negatif_devient_manquant(self):
        # Un salaire <= 0 est une erreur : il devient vide, l'offre est gardée
        df, rapport = nettoyer([offre(annual_salary_usd=-5)])
        self.assertEqual(len(df), 1)
        self.assertTrue(pd.isna(df.iloc[0]["annual_salary_usd"]))

    def test_mois_hors_plage_ligne_retiree(self):
        df, rapport = nettoyer([offre(), offre(job_id="AIJOB0002", posting_month=13)])
        self.assertEqual(rapport["out_of_bounds_values"]["posting_month"], 1)
        self.assertEqual(len(df), 1)

    def test_espaces_retires(self):
        df, rapport = nettoyer([offre(country="  UK ")])
        self.assertEqual(df.iloc[0]["country"], "UK")

    def test_booleens_convertis(self):
        df, rapport = nettoyer([offre(is_llm_role=0)])
        self.assertTrue(df.iloc[0]["is_senior"])
        self.assertFalse(df.iloc[0]["is_llm_role"])

    def test_experience_incoherente_signalee(self):
        # Niveau Senior (6 à 9 ans) mais seulement 2 ans d'expérience
        df, rapport = nettoyer([offre(years_of_experience=2)])
        self.assertTrue(df.iloc[0]["experience_inconsistent"])
        self.assertEqual(rapport["experience_inconsistent"], 1)
        self.assertEqual(len(df), 1)  # signalée, pas supprimée

    def test_salaire_hors_fourchette_signale(self):
        df, rapport = nettoyer([offre(annual_salary_usd=250000.0, salary_tier="Senior ($200-300k)")])
        self.assertTrue(df.iloc[0]["salary_out_of_range"])
        self.assertEqual(rapport["salary_out_of_range"], 1)

    def test_competence_en_double_comptee(self):
        df, rapport = nettoyer([offre(required_skills="Python|SQL|Python")])
        self.assertEqual(rapport["rows_with_duplicate_skill"], 1)
        self.assertEqual(df.iloc[0]["required_skills"], ["Python", "SQL"])

    def test_controles_croises(self):
        # is_senior = 0 alors que le niveau est Senior : incohérence comptée
        df, rapport = nettoyer([offre(is_senior=0)])
        self.assertEqual(rapport["is_senior_mismatch"], 1)
        self.assertEqual(rapport["salary_tier_mismatch"], 0)

    def test_localisation_remote_sur_site(self):
        df, rapport = nettoyer([offre(city="Remote", country="Global", remote_work="On-site",
                                      is_remote_friendly=0)])
        self.assertTrue(df.iloc[0]["is_global_location"])
        self.assertTrue(df.iloc[0]["location_inconsistent"])


if __name__ == "__main__":
    unittest.main()
