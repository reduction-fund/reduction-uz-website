"""Формы изображений и документов в админке (WAGTAILIMAGES_IMAGE_FORM_BASE, WAGTAILDOCS_DOCUMENT_FORM_BASE)."""

from wagtail.documents.forms import BaseDocumentForm
from wagtail.images.forms import BaseImageForm

from .published_files import PublishedFileFormMixin


class ImageForm(PublishedFileFormMixin, BaseImageForm):
    class Meta(BaseImageForm.Meta):
        pass


class DocumentForm(PublishedFileFormMixin, BaseDocumentForm):
    class Meta(BaseDocumentForm.Meta):
        pass
