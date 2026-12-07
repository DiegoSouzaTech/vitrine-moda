from django.shortcuts import render


def home(request):
    sizes = ['PP', 'P', 'M', 'G', 'GG']
    return render(request, 'core/home.html', {'sizes': sizes})