from django.urls import path

from . import views

app_name = "assistant"
urlpatterns = [
    path("<str:lang>/ask/", views.ask, name="ask"),
    path("<str:lang>/event/", views.event, name="event"),
    path("<str:lang>/<path:name>/", views.node, name="node"),
]
