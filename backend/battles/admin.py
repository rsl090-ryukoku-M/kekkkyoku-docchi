from django.contrib import admin
from .models import User, Category, Battle

admin.site.register(User)
admin.site.register(Category)
admin.site.register(Battle)

# Register your models here.
