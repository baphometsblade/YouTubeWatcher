import logging
import time
from typing import List

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from src.video_element import ClickableVideoElement


def _time_str_to_seconds(time_str: str) -> int:
    """Converts a time string of format H:M:S or M:S to seconds"""
    parts = time_str.split(":")
    seconds = 0
    for i, part in enumerate(reversed(parts)):
        seconds += int(part) * (60 ** i)
    return seconds


def watch_current_video(driver: WebDriver, max_time: int = 420) -> None:
    """Watches the YouTube video on the currently selected page.
    Arguments:
    driver - The webdriver, it has to be navigated to a YouTube video before calling this function.
    max_time - Maximum time spent watching this video before aborting.
    """

    # Wait for YouTube to finish loading the player
    player_div = WebDriverWait(driver, 20).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, "div#player.ytd-watch-flexy"))
    )
    start_time = time.time()
    logging.info("Started watching")

    # We wiggle the virtual mouse to prevent YouTube from hiding the player controls,
    # because we read the watched time from there
    move_to_player = webdriver.ActionChains(driver)
    move_to_player.move_to_element_with_offset(player_div, 100, 100)
    wiggle_mouse = webdriver.ActionChains(driver)
    wiggle_mouse.move_by_offset(10, 0)
    wiggle_mouse.pause(1)
    wiggle_mouse.move_by_offset(-10, 0)
    move_to_player.perform()

    duration_in_seconds = 0
    duration_str = "0:00"
    # The duration is not always available from the start
    while duration_in_seconds < 1:
        wiggle_mouse.perform()
        try:
            duration_time_elem = driver.find_element(by=By.CSS_SELECTOR, value="span.ytp-time-duration")
            duration_str = duration_time_elem.get_attribute("textContent")
            if duration_str:
                duration_in_seconds = _time_str_to_seconds(duration_str)
        except:
            pass  # It's fine if the element is not found, we just try again
        time.sleep(1)

    while True:
        # The buttom time bar won't update if it is not visible so move the mouse to show it
        wiggle_mouse.perform()

        current_time_elem = driver.find_element(by=By.CSS_SELECTOR, value="span.ytp-time-current")
        current_time_str = current_time_elem.get_attribute("textContent")
        current_time_in_seconds = _time_str_to_seconds(current_time_str)

        logging.info(f"{current_time_str} of {duration_str}")

        if duration_in_seconds > 0 and current_time_in_seconds >= duration_in_seconds - 5:
            logging.info("Video finished watching.")
            break

        # Resting is important
        time.sleep(5)

        if time.time() - start_time >= max_time:
            logging.warning(f"Stopped watching video after {max_time} seconds.")
            break

    logging.info("finished watching video")


def close_privacy_popup(driver: WebDriver) -> None:
    """YouTube shows a cookie/privacy disclaimer on the first visit which prevents any other action.
    This function waits for the privacy pop-up to appear and clicks the 'Accept all' button.
    """
    driver.get("https://www.youtube.com/")

    accept_selectors = [
        "//button[@aria-label='Accept the use of cookies and other data for the purposes described']",
        "//button[.//span[text()='Accept all']]",
        "//button[contains(., 'Accept all')]",
        "//button[contains(., 'ACCEPT ALL')]",
        "//button[contains(., 'Accept')]",
    ]

    for selector in accept_selectors:
        try:
            accept_button = WebDriverWait(driver, 5).until(EC.element_to_be_clickable((By.XPATH, selector)))
            accept_button.click()
            logging.info("Clicked privacy consent accept button.")
            break
        except:
            logging.debug(f"Could not find privacy consent accept button with selector: {selector}")
    else:
        logging.warning("Could not find or click the privacy consent accept button with any of the selectors.")

    # YouTube will ask if the user wants to sign in on the first visit, clicking no thanks is easy enough
    try:
        no_thanks_btn = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, 'tp-yt-paper-button[aria-label^="No"][aria-label$="thanks"]'))
        )
        no_thanks_btn.click()
    except:
        logging.warning("No login pop up found by close_privacy_popup")


def is_livestream(video_element: WebElement) -> bool:
    """Checks if the given video_element is a livestream instead of a regular video"""
    try:
        badge = video_element.find_element(
            by=By.XPATH, value=".//ytd-badge-supported-renderer//span[contains(text(),'LIVE')]"
        )
        return badge.is_displayed()
    except:
        return False


def do_search(driver: WebDriver, search_term: str) -> List[ClickableVideoElement]:
    """ Search youtube for the search_term and return the results """
    # Input the search term and confirm
    search_box = WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.CSS_SELECTOR, "input#search")))
    assert "Search" in search_box.get_attribute("placeholder")
    search_box.clear()
    search_box.send_keys(search_term)
    WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.ID, 'search-icon-legacy'))).click()

    # Wait for results page to load
    WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.TAG_NAME, "ytd-video-renderer")))

    # Get all results
    video_title_elems = driver.find_elements(by=By.TAG_NAME, value="ytd-video-renderer")
    videos = []
    for element in video_title_elems:
        if not is_livestream(element):
            videos.append(ClickableVideoElement(element))
    return videos


def get_video_suggestions(driver: WebDriver, suggestion_count: int = 1) -> List[ClickableVideoElement]:
    """ Get suggestion_count number of video suggestions from the sidebar of the current video. """
    WebDriverWait(driver, 20).until(
        EC.element_to_be_clickable(
            (
                By.CSS_SELECTOR,
                "ytd-compact-video-renderer.ytd-watch-next-secondary-results-renderer",
            )
        )
    )

    yt_app = driver.find_element(by=By.TAG_NAME, value="ytd-app")

    suggestions = []
    prev_suggestion_count = -1

    # Video suggestions are generated lazily while scrolling.
    # So we need to scroll far enough to get the number of suggestions we want.
    while suggestion_count > len(suggestions) > prev_suggestion_count:
        driver.execute_script(f'window.scrollTo(0, {int(yt_app.get_attribute("scrollHeight"))});')
        # Give YouTube a bit of time to load suggestions
        time.sleep(1)
        try:
            WebDriverWait(driver, 20).until_not(
                EC.visibility_of_element_located((By.CSS_SELECTOR, "paper-spinner.yt-next-continuation#spinner"))
            )
        except:
            logging.warning("Suggestion scroller failed to detect spinner")
        prev_suggestion_count = len(suggestions)
        # Suggestions are not recycled, the total amount of elements is accurate
        suggestions = driver.find_elements(
            by=By.CSS_SELECTOR, value="ytd-compact-video-renderer.ytd-watch-next-secondary-results-renderer"
        )

    # Enough suggestions are displayed, we can collect them
    videos = []
    for element in suggestions[0:suggestion_count]:
        if not is_livestream(element):
            videos.append(ClickableVideoElement(element))
    return videos


def get_channel_videos(driver: WebDriver, channel_url: str) -> List[ClickableVideoElement]:
    """ Navigates to channel_url and gets videos from the channel page. """
    driver.get(f"{channel_url}/videos")
    # Wait for results page to load
    WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.TAG_NAME, "ytd-grid-video-renderer")))
    channel_name = driver.find_element(by=By.CSS_SELECTOR, value="ytd-channel-name yt-formatted-string").text
    # Get all results
    video_title_elems = driver.find_elements(by=By.TAG_NAME, value="ytd-grid-video-renderer")
    videos = []
    for element in video_title_elems:
        if not is_livestream(element):
            videos.append(ClickableVideoElement(element, channel_name))
    return videos
