from django.contrib import admin

from .models import Attachment, Job, JobEvent, Result, Script, TaskType


@admin.register(TaskType)
class TaskTypeAdmin(admin.ModelAdmin):
    list_display = ["slug", "name", "requires_script", "is_active"]


@admin.register(Script)
class ScriptAdmin(admin.ModelAdmin):
    list_display = ["task_type", "version", "user", "is_active", "created_at"]
    list_filter = ["task_type", "is_active"]


class JobEventInline(admin.TabularInline):
    model = JobEvent
    extra = 0


class AttachmentInline(admin.TabularInline):
    model = Attachment
    extra = 0


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ["id", "task_type", "user", "status", "created_at"]
    list_filter = ["status", "task_type"]
    inlines = [AttachmentInline, JobEventInline]


@admin.register(Result)
class ResultAdmin(admin.ModelAdmin):
    list_display = ["job", "created_at"]
