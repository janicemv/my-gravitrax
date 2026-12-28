from django.urls import path

from . import views

app_name = "catalog"
urlpatterns = [
    path("", views.track_list, name="track_list"),
    path("tracks/<int:pk>/", views.track_detail, name="track_detail"),
    path("sets/", views.set_list, name="set_list"),
    path("sets/<slug:slug>/", views.set_detail, name="set_detail"),
    path("sets/<slug:slug>/quantidade/", views.set_quantity, name="set_quantity"),
    path("colecao/", views.collection, name="collection"),
    path("colecao/pecas/", views.collection_pieces, name="collection_pieces"),
]
