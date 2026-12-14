from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Choice, Course, Enrollment, Question, Submission


class ExamTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana', first_name='Ana')
        self.course = Course.objects.create(name='Django', description='d')
        self.enrollment = Enrollment.objects.create(user=self.user, course=self.course)
        self.question = Question.objects.create(course=self.course, content='Q1', grade=60)
        self.right_a = Choice.objects.create(question=self.question, content='A', is_correct=True)
        self.right_b = Choice.objects.create(question=self.question, content='B', is_correct=True)
        self.wrong = Choice.objects.create(question=self.question, content='C')
        self.client.force_login(self.user)

    def send(self, *choices):
        data = {f'choice_{c.id}': c.id for c in choices}
        return self.client.post(reverse('onlinecourse:submit', args=(self.course.id,)), data, follow=True)

    def test_all_correct_passes(self):
        response = self.send(self.right_a, self.right_b)
        self.assertContains(response, 'Congratulations, Ana!')
        self.assertContains(response, '60/60 (100%)')

    def test_partial_wrong_or_empty_answers_fail(self):
        for choices in ([self.right_a], [self.right_a, self.right_b, self.wrong], []):
            response = self.send(*choices)
            self.assertContains(response, '0/60 (0%)')
            self.assertNotContains(response, 'Congratulations')

    def test_choices_from_other_courses_are_ignored(self):
        other = Course.objects.create(name='Other', description='d')
        question = Question.objects.create(course=other, content='X')
        self.send(Choice.objects.create(question=question, content='X', is_correct=True))
        self.assertEqual(Submission.objects.get().choices.count(), 0)

    def test_result_is_private(self):
        submission = Submission.objects.create(enrollment=self.enrollment)
        url = reverse('onlinecourse:exam_result', args=(self.course.id, submission.id))
        self.client.force_login(User.objects.create_user('eve'))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_exam_requires_enrollment(self):
        self.client.force_login(User.objects.create_user('eve'))
        details = self.client.get(reverse('onlinecourse:course_details', args=(self.course.id,)))
        self.assertNotContains(details, 'Start Exam')
        self.send(self.right_a)
        self.assertEqual(Submission.objects.count(), 0)
