from django.contrib import admin
from .models import Restaurant, MenuCategory, MenuItem, RestaurantHours

@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_display = ('name','owner','city','status','is_featured')
    list_editable = ('status','is_featured')
    list_filter = ('status','city')

admin.site.register(MenuCategory)
admin.site.register(MenuItem)
admin.site.register(RestaurantHours)
