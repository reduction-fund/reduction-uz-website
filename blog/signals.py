"""Удаление файла видео с диска вместе с записью и при замене файла."""

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import Video


@receiver(post_delete, sender=Video)
def delete_video_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.delete(save=False)


@receiver(pre_save, sender=Video)
def remember_previous_file(sender, instance, **kwargs):
    instance._previous_file = (
        Video.objects.filter(pk=instance.pk).values_list("file", flat=True).first() if instance.pk else None
    )


@receiver(post_save, sender=Video)
def delete_replaced_video_file(sender, instance, **kwargs):
    old = getattr(instance, "_previous_file", None)
    if old and old != instance.file.name:
        instance.file.storage.delete(old)
