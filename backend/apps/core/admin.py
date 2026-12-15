from django.contrib import admin
from .models import User, Address

from django.contrib.auth.admin import UserAdmin

@admin.register(User)
class AccountAdmin(UserAdmin):
    list_display = ['email','username','user_type','is_staff']
    fieldsets = UserAdmin.fieldsets + (('MEAL-MATE',{'fields':('user_type','phone','is_verified')}),)
    add_fieldsets = UserAdmin.add_fieldsets + (('MEAL-MATE',{'fields':('email','user_type')}),)

admin.site.register(Address)
