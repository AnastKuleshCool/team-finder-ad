from django.core.management.base import BaseCommand
from django.db import transaction

from projects.models import Project
from users.models import Skill, User

DEMO_PASSWORD = "demo-pass-2025"

# формат: (email, имя, фамилия, навыки, проекты)
DEMO_USERS = [
    ("anna@demo.teamfinder", "Анна", "Иванова", ["Python", "Django", "PostgreSQL"],
     ["Трекер привычек", "Бот для книжного клуба"]),
    ("boris@demo.teamfinder", "Борис", "Петров", ["JavaScript", "React"],
     ["Карта велодорожек"]),
    ("vera@demo.teamfinder", "Вера", "Сидорова", ["Figma", "UX"],
     ["Дизайн-система для pet-проектов"]),
    ("gleb@demo.teamfinder", "Глеб", "Кузнецов", ["Go", "Docker", "PostgreSQL"],
     ["Сервис коротких ссылок", "Мониторинг домашнего сервера"]),
    ("daria@demo.teamfinder", "Дарья", "Смирнова", ["Python", "Data Science"],
     ["Анализ цен на продукты"]),
    ("egor@demo.teamfinder", "Егор", "Попов", ["Kotlin", "Android"],
     ["Приложение для списка покупок"]),
    ("zhanna@demo.teamfinder", "Жанна", "Волкова", ["C++", "Unity"],
     ["Инди-игра про космос"]),
    ("ilya@demo.teamfinder", "Илья", "Соколов", ["Python", "FastAPI", "Docker"],
     ["API расписания электричек"]),
    ("kira@demo.teamfinder", "Кира", "Лебедева", ["JavaScript", "Vue"],
     ["Сайт волонтёрского проекта"]),
    ("lev@demo.teamfinder", "Лев", "Козлов", ["Rust"],
     ["Консольный менеджер заметок"]),
    ("maria@demo.teamfinder", "Мария", "Новикова", ["QA", "Python"],
     ["Автотесты для open source"]),
    ("nikita@demo.teamfinder", "Никита", "Морозов", ["Swift", "iOS"],
     ["Дневник тренировок"]),
    ("olga@demo.teamfinder", "Ольга", "Павлова", ["Django", "HTML", "CSS"],
     ["Портфолио для фотографов"]),
]


class Command(BaseCommand):
    help = (
        "Создаёт демонстрационных пользователей, навыки и проекты. "
        "Повторный запуск ничего не удаляет и не дублирует."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        users_created = projects_created = 0
        for email, name, surname, skill_names, project_names in DEMO_USERS:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={"name": name, "surname": surname,
                          "about": f"Демонстрационный аккаунт. Навыки: {', '.join(skill_names)}."},
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=["password"])
                users_created += 1

            for skill_name in skill_names:
                skill = (Skill.objects.filter(name__iexact=skill_name).first()
                         or Skill.objects.create(name=skill_name))
                user.skills.add(skill)

            for project_name in project_names:
                project, created = Project.objects.get_or_create(
                    owner=user, name=project_name,
                    defaults={
                        "description": f"Ищем единомышленников для проекта «{project_name}».",
                    },
                )
                project.participants.add(user)
                projects_created += created

        # добавляю людей в чужие проекты, чтобы списки участников были не пустые
        users = list(User.objects.filter(email__endswith="@demo.teamfinder").order_by("id"))
        for index, user in enumerate(users):
            neighbour = users[(index + 1) % len(users)]
            project = neighbour.owned_projects.order_by("id").first()
            if project and project.status == Project.STATUS_OPEN:
                project.participants.add(user)

        self.stdout.write(self.style.SUCCESS(
            f"Готово: новых пользователей {users_created}, новых проектов {projects_created}. "
            f"Пароль демо-аккаунтов: {DEMO_PASSWORD}"
        ))
