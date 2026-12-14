from django.http import HttpResponseRedirect
from .models import Course, Enrollment, Choice, Submission
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404, render, redirect
from django.urls import reverse
from django.views import generic
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
import logging
# Get an instance of a logger
logger = logging.getLogger(__name__)

# Minimum percentage required to pass an exam
PASSING_GRADE = 80
# Create your views here.


def registration_request(request):
    context = {}
    if request.method == 'GET':
        return render(request, 'onlinecourse/user_registration_bootstrap.html', context)
    elif request.method == 'POST':
        # Check if user exists
        username = request.POST['username']
        password = request.POST['psw']
        first_name = request.POST['firstname']
        last_name = request.POST['lastname']
        user_exist = False
        try:
            User.objects.get(username=username)
            user_exist = True
        except:
            logger.error("New user")
        if not user_exist:
            user = User.objects.create_user(username=username, first_name=first_name, last_name=last_name,
                                            password=password)
            login(request, user)
            return redirect("onlinecourse:index")
        else:
            context['message'] = "User already exists."
            return render(request, 'onlinecourse/user_registration_bootstrap.html', context)


def login_request(request):
    context = {}
    if request.method == "POST":
        username = request.POST['username']
        password = request.POST['psw']
        user = authenticate(username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('onlinecourse:index')
        else:
            context['message'] = "Invalid username or password."
            return render(request, 'onlinecourse/user_login_bootstrap.html', context)
    else:
        return render(request, 'onlinecourse/user_login_bootstrap.html', context)


def logout_request(request):
    logout(request)
    return redirect('onlinecourse:index')


def check_if_enrolled(user, course):
    is_enrolled = False
    if user.id is not None:
        # Check if user enrolled
        num_results = Enrollment.objects.filter(user=user, course=course).count()
        if num_results > 0:
            is_enrolled = True
    return is_enrolled


# CourseListView
class CourseListView(generic.ListView):
    template_name = 'onlinecourse/course_list_bootstrap.html'
    context_object_name = 'course_list'

    def get_queryset(self):
        user = self.request.user
        courses = Course.objects.order_by('-total_enrollment')[:10]
        for course in courses:
            if user.is_authenticated:
                course.is_enrolled = check_if_enrolled(user, course)
        return courses


class CourseDetailView(generic.DetailView):
    model = Course
    template_name = 'onlinecourse/course_details_bootstrap.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_enrolled'] = check_if_enrolled(self.request.user, self.object)
        return context


def enroll(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    user = request.user

    is_enrolled = check_if_enrolled(user, course)
    if not is_enrolled and user.is_authenticated:
        # Create an enrollment
        Enrollment.objects.create(user=user, course=course, mode='honor')
        course.total_enrollment += 1
        course.save()

    return HttpResponseRedirect(reverse(viewname='onlinecourse:course_details', args=(course.id,)))


# Collect the ids of the selected choices (inputs named "choice_<id>") from the exam form
def extract_answers(request):
    submitted_answers = []
    for key, value in request.POST.items():
        if key.startswith('choice_') and value.isdecimal():
            submitted_answers.append(int(value))
    return submitted_answers


# Create an exam submission for the user's enrollment in the course
@login_required(login_url='onlinecourse:login')
@require_POST
def submit(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    enrollment = Enrollment.objects.filter(user=request.user, course=course).first()
    if enrollment is None:
        return redirect('onlinecourse:course_details', pk=course.id)

    submission = Submission.objects.create(enrollment=enrollment)
    # Only accept choices that belong to this course
    submission.choices.set(
        Choice.objects.filter(id__in=extract_answers(request), question__course=course)
    )
    return redirect('onlinecourse:exam_result', course_id=course.id, submission_id=submission.id)


# Grade a submission and show the result of each question
@login_required(login_url='onlinecourse:login')
def show_exam_result(request, course_id, submission_id):
    course = get_object_or_404(Course, pk=course_id)
    # A learner can only see their own submissions
    submission = get_object_or_404(
        Submission, pk=submission_id, enrollment__course=course, enrollment__user=request.user
    )
    selected_ids = set(submission.choices.values_list('id', flat=True))

    score = 0
    total = 0
    results = []
    for question in course.question_set.prefetch_related('choice_set'):
        is_correct = question.is_get_score(selected_ids)
        total += question.grade
        if is_correct:
            score += question.grade
        results.append({'question': question, 'is_correct': is_correct})

    grade = round(score * 100 / total) if total else 0
    context = {
        'course': course,
        'submission': submission,
        'selected_ids': selected_ids,
        'results': results,
        'score': score,
        'total': total,
        'grade': grade,
        'passed': total > 0 and score * 100 >= PASSING_GRADE * total,
    }
    return render(request, 'onlinecourse/exam_result_bootstrap.html', context)
