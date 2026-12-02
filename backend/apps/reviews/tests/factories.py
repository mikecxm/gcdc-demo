import factory
from django.contrib.auth import get_user_model

from apps.conferences.models import Article, ArticleStatus, ArticleVersion, ThematicLine
from apps.users.models import Role, RoleName, UserRole


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"hu13-{n}@example.test")
    full_name = factory.Sequence(lambda n: f"Jurado QA {n}")
    affiliation = "Universidad QA"

    @factory.post_generation
    def committee(self, create, extracted, **kwargs):
        if create:
            role, _ = Role.objects.get_or_create(name=RoleName.COMITE)
            UserRole.objects.get_or_create(user=self, role=role)


class ThematicLineFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ThematicLine

    name = factory.Sequence(lambda n: f"Tema QA {n}")


class ArticleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Article

    title = factory.Sequence(lambda n: f"Consenso QA {n}")
    abstract = "Estudio de consenso entre tres evaluadores independientes."
    keywords = "consenso, evaluación"
    responsible_author = factory.SubFactory(UserFactory)
    thematic_line = factory.SubFactory(ThematicLineFactory)
    status = ArticleStatus.EN_REVISION


class VersionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ArticleVersion

    article = factory.SubFactory(ArticleFactory)
    version_number = 1
    pdf_url = "qa/hu13.pdf"


def evaluation_case():
    from apps.conferences.models import ArticleReviewer

    version = VersionFactory()
    reviewers = UserFactory.create_batch(3)
    for reviewer in reviewers:
        ArticleReviewer.objects.create(article=version.article, reviewer=reviewer)
    return version, reviewers


def vote_payload(version, decision="ACEPTADO"):
    return dict(version_id=version.pk, originality_score="4.0",
                technical_quality_score="4.0", relevance_score="4.0",
                comments="La metodología y los resultados están debidamente sustentados.",
                decision=decision)
