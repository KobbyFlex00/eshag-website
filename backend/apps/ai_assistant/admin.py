from django.contrib import admin
from django.core.cache import cache
from .models import EstimatorSubmission, ChatMessage, KnowledgeEntry
from .knowledge import CACHE_KEY


@admin.register(EstimatorSubmission)
class EstimatorSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'project_category', 'floor_area_sqm', 'floors',
        'finish_quality', 'estimated_total_low', 'estimated_total_high',
        'contact_name', 'created_at'
    )
    list_filter = ('project_category', 'finish_quality', 'created_at')
    search_fields = ('contact_name', 'contact_email', 'contact_phone')
    readonly_fields = (
        'estimated_materials_cost', 'estimated_labor_cost',
        'estimated_management_cost', 'estimated_total_low',
        'estimated_total_high', 'created_at'
    )


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ('session_id', 'sender', 'content_preview', 'created_at')
    list_filter = ('sender', 'created_at')
    search_fields = ('session_id', 'content')
    readonly_fields = ('session_id', 'sender', 'content', 'created_at')

    def content_preview(self, obj):
        return obj.content[:80] + "..." if len(obj.content) > 80 else obj.content
    content_preview.short_description = "Message"


@admin.register(KnowledgeEntry)
class KnowledgeEntryAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'is_active', 'display_order', 'updated_at')
    list_filter = ('category', 'is_active')
    list_editable = ('is_active', 'display_order')
    search_fields = ('title', 'content')

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        cache.delete(CACHE_KEY)

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        cache.delete(CACHE_KEY)
