from django import forms
from django.contrib.auth import authenticate, password_validation

from .models import Skill, User

MAX_AVATAR_SIZE = 5 * 1024 * 1024


class RegistrationForm(forms.ModelForm):
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput, strip=False,)

    class Meta:
        model = User
        fields = ("name", "surname", "email")

    def clean_email(self):
        return self.cleaned_data["email"].lower()

    def _post_clean(self):
        super()._post_clean()
        password = self.cleaned_data.get("password")
        if password:
            try:
                password_validation.validate_password(password, self.instance)
            except forms.ValidationError as error:
                self.add_error("password", error)

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(label="Email")
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput, strip=False,)

    error_messages = {"invalid_login": "Неверный email или пароль"}

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get("email")
        password = cleaned_data.get("password")
        if email and password:
            self.user = authenticate(self.request, email=email.lower(), password=password)
            if self.user is None:
                raise forms.ValidationError(self.error_messages["invalid_login"],
                                            code="invalid_login")
        return cleaned_data


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("name", "surname", "avatar", "about", "phone", "github_url")
        widgets = {
            "avatar": forms.FileInput(attrs={"accept": "image/*"}),
            "about": forms.Textarea(attrs={"rows": 4}),
            "phone": forms.TextInput(attrs={"placeholder": "+7XXXXXXXXXX"}),
            "github_url": forms.URLInput(attrs={"placeholder": "https://github.com/username"}),
        }

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if avatar and getattr(avatar, "size", 0) > MAX_AVATAR_SIZE:
            raise forms.ValidationError("Размер аватара не должен превышать 5 МБ.")
        return avatar


class SkillNameField(forms.CharField):
    def to_python(self, value):
        if not isinstance(value, str):
            raise forms.ValidationError("Укажите название навыка")
        name = " ".join(value.split())
        if name and not name.isprintable():
            raise forms.ValidationError("Название навыка содержит недопустимые символы")
        return super().to_python(name)


class SkillNameForm(forms.Form):
    name = Skill._meta.get_field("name").formfield(form_class=SkillNameField)
