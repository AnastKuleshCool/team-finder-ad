from django import forms

from .models import Project


class ProjectForm(forms.ModelForm):
    # одна форма и для создания, и для редактирования.
    # owner и participants специально не в форме: их ставит view,
    # чтобы автора нельзя было подменить через POST

    class Meta:
        model = Project
        fields = ("name", "description", "github_url", "status")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "github_url": forms.URLInput(attrs={"placeholder": "https://github.com/user/repo"}),
        }
